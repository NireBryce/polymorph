#!/usr/bin/env python3
"""List what a repository is waiting for: files from helen that are out of date, dates
that have passed, and pull requests that stay open.

  repo_status.py [--repo DIR] [--offline] [--brief]

It changes nothing. Something is due when one of these is true:
  - the files from helen were compared with its newest commit `helen-days` ago or longer,
    and helen has newer commits now. When helen cannot be reached, only the days count;
  - a Markdown file has a line such as `Last checked: 2026-01-05`, and the date is older
    than the number of days that `dates` has for this label;
  - a Markdown file says `expires 2026-01-05` or `Expiry: 2026-01-05`, and the date has
    passed or comes within `expires-days`;
  - a pull request is open for `pull-days` or longer. Its title is not printed, because
    anybody can write one;
  - files that a doc cites changed after the doc, and its score is `drift-score` or more.
    This needs the skill `docs-audit-all`, whose script doc_drift.py says what the score is.

An entry leaves the list when somebody deals with it, so there is no date of the last
review to keep.

The date has to be on the line of its label. Between the two there can be signs such as
`**`, and no words. Only files that git tracks count, and no copies of helen's skills.
Code blocks do not count, and neither does code in a line that has the label too.

--offline uses no network, so it leaves out the pull requests. --brief is for a hook: it
prints one line, or nothing when nothing is due. It leaves out the pull requests and the
docs, and asks helen for its newest commit only when `helen-days` have passed.

Settings come from the [repo-status] table of `.helen/config.toml` or
`.agents/.helen/config.toml` in the repository. All are optional:

  helen-days    days until the files from helen are due; default: 7
  pull-days     days until an open pull request is due; default: 7
  expires-days  how many days before it expires something is due; default: 21
  drift-score   the score that makes a doc due; default: 2
  dates         labels, each with its days; default: ["Last checked: 90"]
  exclude       starts of paths that are not read; default: none
  command       how to get the whole list here, for the line of --brief; default: this
                script's path

--repo is any directory in the checkout (default: the current one).

Exit status: 0; 1 on a refusal; 2 on usage; 3 when something could not be checked, so that
the list can be incomplete. Python 3.11+, standard library only.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

CONFIG_FOLDERS = (".helen", ".agents/.helen")
CONFIG_PATHS = (".helen/config.toml", ".agents/.helen/config.toml")
DEFAULTS = {"helen-days": 7, "pull-days": 7, "expires-days": 21, "drift-score": 2,
            "dates": ["Last checked: 90"], "exclude": [], "command": ""}
HELEN = "https://github.com/NireBryce/helen"
DATE = r"(\d{4}-\d{2}-\d{2})"
# What can be between a label and its date: signs, and no letters or digits.
BETWEEN = r"[^\w\n]{1,12}"
EXPIRES = re.compile(rf"\b(?:expires|expiry|valid until)\b{BETWEEN}{DATE}\b", re.I)
# Code in a line that holds words, such as an example of a label with its date.
CODE_WITH_WORDS = re.compile(r"`[^`\n]*[A-Za-z][^`\n]*`")
# The rest of the line has no backtick. With one it is inline code, as in ```x```.
FENCE = re.compile(r"^ {0,3}(`{3,}(?!.*`)|~{3,})")
NETWORK_SECONDS = 5         # for the one question that --brief asks


class NotChecked(Exception):
    """Something that has to be read cannot be read."""


def run(command, seconds=None):
    try:
        return subprocess.run(command, capture_output=True, text=True, errors="replace",
                              env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
                              timeout=seconds)
    except FileNotFoundError:
        raise NotChecked(f"{command[0]} is not installed") from None
    except subprocess.TimeoutExpired:
        raise NotChecked(f"no answer in {seconds} seconds") from None


def failure(result):
    lines = (result.stderr or result.stdout).strip().splitlines()
    return lines[-1] if lines else f"exit status {result.returncode}"


def plural(count, word):
    return f"{count} {word}" + ("" if count == 1 else "s")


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


class Status:
    def __init__(self, directory, offline, brief):
        result = run(["git", "-C", directory, "rev-parse", "--show-toplevel"])
        if result.returncode:
            sys.exit(f"refusing: {directory} is not in a git working tree")
        self.top = Path(result.stdout.rstrip("\n"))
        self.offline, self.brief = offline, brief
        self.today = datetime.datetime.now(datetime.timezone.utc).date()
        # What is due: (days that it is overdue or old, text). What was looked at, and
        # what could not be.
        self.due, self.looked_at, self.not_checked = [], [], []
        self.read_config()

    def read_config(self):
        self.settings = read_table(self.top, "repo-status", DEFAULTS)
        self.folder = next((self.top / name for name in CONFIG_FOLDERS
                            if (self.top / name / "config.toml").is_file()), None)
        # `source` and `ref` of helen are at the top of the file.
        self.config = tomllib.loads((self.folder / "config.toml").read_text()) \
            if self.folder else {}
        self.labels = []
        for entry in self.settings["dates"]:
            match = re.fullmatch(r"\s*(\S.*?)\s*:\s*(\d+)\s*", entry)
            if not match:
                sys.exit(f"refusing: {entry!r} in `dates` is not \"label: days\"")
            self.labels.append((match[1], int(match[2]), re.compile(
                rf"(?<!\w){re.escape(match[1])}{BETWEEN}{DATE}\b")))

    def git(self, *args):
        result = run(["git", "-C", str(self.top), *args])
        if result.returncode:
            raise NotChecked(failure(result))
        return result.stdout

    def days_since(self, text):
        """The days since a date such as 2026-01-05, or None when it is not a date."""
        try:
            return (self.today - datetime.date.fromisoformat(text[:10])).days
        except ValueError:
            return None

    def collect(self):
        parts = [("helen's files", self.look_at_helen), ("dates", self.look_at_dates)]
        if not self.offline and not self.brief:
            parts.append(("pull requests", self.look_at_pulls))
        if not self.brief:
            parts.append(("docs", self.look_at_docs))
        for name, look in parts:
            try:
                look()
            except NotChecked as error:
                self.not_checked.append(f"{name}: {error}")
        self.due.sort(key=lambda entry: -entry[0])

    # ---- helen

    def look_at_helen(self):
        """The lock files say which commit of helen the files are from, and when that was
        last compared with the newest one."""
        locks = []
        for path in sorted(self.folder.glob("*lock.json")) if self.folder else ():
            try:
                lock = json.loads(path.read_text())
            except ValueError as error:
                raise NotChecked(f"cannot read {path.name}: {error}") from None
            if not isinstance(lock, dict):
                raise NotChecked(f"cannot read {path.name}: it is not a lock file")
            if lock.get("commit") and lock.get("source", "helen") == "helen":
                updated = lock.get("updated") or self.git(
                    "log", "-1", "--no-show-signature", "--format=%cs", "--",
                    str(path)).strip()
                days = self.days_since(updated)
                if days is None:
                    raise NotChecked(f"{path.name} has no date, and is in no commit")
                name = path.name.removesuffix("lock.json").rstrip("-") or "skills"
                locks.append((days, name, lock["commit"]))
        if not locks:
            return
        self.looked_at.append(f"{len(locks)} lock file(s) of helen")
        old = [lock for lock in locks if lock[0] >= self.settings["helen-days"]]
        what = "were last compared with helen"
        if old and not self.offline:
            try:
                newest = self.newest_helen()
            except NotChecked as error:
                # The days still say that somebody has to look.
                self.not_checked.append(f"helen: {error}")
            else:
                old = [lock for lock in old if lock[2] != newest]
                what = ("are out of date: helen has newer commits. They were last "
                        "compared with it")
        if old:
            days = max(old)[0]
            self.due.append((days, f"the files from helen ({', '.join(name for _, name, _ in old)}) "
                                   f"{what} {plural(days, 'day')} ago\n"
                                   f"      python3 {self.folder.relative_to(self.top)}"
                                   "/helen.py sync --all --update"))

    def newest_helen(self):
        source, ref = str(self.config.get("source", HELEN)), str(self.config.get("ref", "main"))
        if re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", ref):
            return ref                  # the config asks for this commit
        result = run(["git", "ls-remote", "--", source, ref, f"{ref}^{{}}"],
                     NETWORK_SECONDS if self.brief else 60)
        if result.returncode:
            raise NotChecked(f"cannot read {source}: {failure(result)}")
        # git also lists `x/main` for `main`. `^{}` is the commit of a tag.
        found = {name: commit for commit, name in
                 (line.split("\t") for line in result.stdout.splitlines())}
        for name in (f"refs/heads/{ref}", f"refs/tags/{ref}^{{}}", f"refs/tags/{ref}"):
            if name in found:
                return found[name]
        raise NotChecked(f"{source} has no {ref}")

    # ---- dates

    def lines(self):
        """(path, number, line) of the Markdown files that git tracks, without code."""
        copies = tuple(f"{folder}/skills/remote/" for folder in CONFIG_FOLDERS)
        for name in self.git("ls-files", "-z", "--", "*.md").split("\0"):
            path = self.top / name
            if not name or name.startswith((*copies, *self.settings["exclude"])) \
                    or path.is_symlink() or not path.is_file():
                continue
            fence = ""
            for number, line in enumerate(path.read_text(errors="replace").split("\n"), 1):
                mark = FENCE.match(line)
                if mark and not fence:
                    fence = mark[1]
                elif mark and mark[1].startswith(fence) and line.strip() == mark[1]:
                    fence = ""
                elif not fence:
                    yield name, number, CODE_WITH_WORDS.sub("", line)

    def look_at_dates(self):
        seen, old = 0, {}
        for name, number, line in self.lines():
            for label, limit, pattern in self.labels:
                for match in pattern.finditer(line):
                    days = self.days_since(match[1])
                    seen += days is not None
                    if days is not None and days >= limit:
                        old.setdefault((name, label, limit), []).append((days, number))
            for match in EXPIRES.finditer(line):
                days = self.days_since(match[1])
                seen += days is not None
                if days is not None and days >= -self.settings["expires-days"]:
                    when = f"{plural(days, 'day')} ago" if days > 0 else (
                        f"in {plural(-days, 'day')}" if days else "today")
                    self.due.append((days, f"{name}:{number} something expire"
                                     + ("d " if days > 0 else "s ")
                                     + f"on {match[1]}, {when}"))
        for (name, label, limit), entries in old.items():
            days, number = max(entries, key=lambda entry: (entry[0], -entry[1]))
            count = "" if len(entries) == 1 else f"{len(entries)} entries, the oldest from "
            self.due.append((days, f"{name}:{number} \"{label}\": {count}"
                                   f"{plural(days, 'day')} ago (limit {limit})"))
        self.looked_at.append(f"{seen} dated entries")

    # ---- pull requests

    def look_at_pulls(self):
        url = self.git("remote", "get-url", "origin").strip()
        match = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", url)
        if not match:
            raise NotChecked("origin is not a repository on GitHub")
        pulls, page = [], 1
        while True:
            result = run(["gh", "api", f"repos/{match[1]}/pulls?state=open&per_page=100"
                                       f"&page={page}"])
            if result.returncode:
                raise NotChecked(failure(result))
            try:
                part = json.loads(result.stdout)
            except ValueError:
                raise NotChecked("gh gave no JSON") from None
            pulls += part
            if len(part) < 100:
                break
            page += 1
        self.looked_at.append(f"{len(pulls)} open pull request(s)")
        for pull in pulls:
            days = self.days_since(pull["created_at"])
            if days >= self.settings["pull-days"]:
                self.due.append((days, f"{pull['html_url']} is open for "
                                       f"{plural(days, 'day')}"))

    # ---- docs

    def look_at_docs(self):
        # Beside this skill in a repository, and in another plugin in a helen checkout.
        name, here = "docs-audit-all/scripts/doc_drift.py", Path(__file__).resolve()
        script = next((path for path in (here.parents[2] / name,
                                         *here.parents[4].glob(f"*/skills/{name}"))
                       if path.is_file()), None)
        if script is None:              # the repository does not take that skill
            return
        result = run([sys.executable, "-B", str(script), "--json", "--repo", str(self.top)])
        try:
            docs = json.loads(result.stdout)
        except ValueError:
            raise NotChecked(f"{script.name}: {failure(result)}") from None
        self.looked_at.append(f"{len(docs)} docs")
        limit = self.settings["drift-score"]
        changed = [doc for doc in docs if doc["score"] >= limit]
        if changed:
            # It has no number of days, so it comes last.
            self.due.append((float("-inf"), f"{plural(len(changed), 'doc')} may be out of "
                             "date: files that they cite changed since. The first: "
                             + ", ".join(doc["doc"] for doc in changed[:3])))

    # ---- the answer

    def show(self):
        if self.due:
            print(f"{len(self.due)} due:")
        for _, text in self.due:
            print(f"  - {text}")
        for text in self.not_checked:
            print(f"not checked: {text}")
        if not self.due and not self.not_checked:
            print("nothing is due")
        print("looked at: " + (", ".join(self.looked_at) or "nothing")
              + (". --offline leaves out the pull requests" if self.offline else ""))

    def show_brief(self):
        if self.due or self.not_checked:
            script = Path(__file__).resolve()
            if script.is_relative_to(self.top):
                script = script.relative_to(self.top)
            command = self.settings["command"] or f"python3 {script}"
            print(f"repo-status: {len(self.due)} thing(s) due"
                  + (f", the oldest: {self.due[0][1].splitlines()[0]}" if self.due else "")
                  + (f"; not checked: {'; '.join(self.not_checked)}"
                     if self.not_checked else "") + f". The whole list: {command}")


def main():
    parser = argparse.ArgumentParser(prog="repo_status.py",
                                     description=" ".join(__doc__.split("\n\n")[0].split()))
    parser.add_argument("--repo", default=".", help="a directory in the checkout")
    parser.add_argument("--offline", action="store_true",
                        help="use no network, and leave out the pull requests")
    parser.add_argument("--brief", action="store_true",
                        help="one line for a hook, or nothing when nothing is due")
    args = parser.parse_args()
    # A git hook exports these, and they would redirect every git call.
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                 "GIT_PREFIX"):
        os.environ.pop(name, None)
    try:
        status = Status(args.repo, args.offline, args.brief)
    except NotChecked as error:
        sys.exit(f"refusing: {error}")
    status.collect()
    (status.show_brief if args.brief else status.show)()
    return 3 if status.not_checked else 0


if __name__ == "__main__":
    sys.exit(main())
