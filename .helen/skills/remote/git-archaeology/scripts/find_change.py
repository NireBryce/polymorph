#!/usr/bin/env python3
"""List every commit that added or removed a piece of text.

  find_change.py [--repo DIR] <text>

<text> is matched exactly, inside one line, in every file and on every
branch, whatever the files were called at the time. Each commit is one line,
newest first:

  <hash> <date> <what happened>  <file> (-1), <file> (+1)  <subject>

The date is the committer date, which is when the commit landed. What
happened is `added`, `removed`, or `removed+added` when the commit took the text
out of one file and put it in another as often. That is a move, or a removal
that a document in the same commit quotes: the file names tell which. A merge is
listed only when the merge itself changed the text, for example while resolving a
conflict.

A line moved within one file is not listed, because the number of times the
text occurs there stays the same.

In a shallow clone the older history is absent. The script says so, and marks
a commit at the cut `history starts here`, because that commit seems to add
every line that was already there.

It changes nothing. Exit status: 0 when it lists a commit; 1 when there is none, or
on a refusal; 3 when it finds none in a shallow clone, so that the answer is not known;
2 on usage.
Python 3.11+, standard library only.
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

MARK = "\x01commit\x02"


def git(*args, repo):
    result = subprocess.run(["git", "-C", str(repo), "-c", "core.quotePath=off",
                             *args], capture_output=True)
    # Not text=True, which would also turn a carriage return into a newline.
    result.stdout = result.stdout.decode(errors="replace")
    result.stderr = result.stderr.decode(errors="replace")
    return result


def shallow_commits(repo):
    """The commits a shallow clone was cut at; empty for a full clone."""
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir",
                 repo=repo).stdout.strip()
    path = Path(common) / "shallow"
    return set(path.read_text().split()) if path.is_file() else set()


def read_log(log, text):
    """[(hash, date, parent count, subject, {file: net change})] for each entry
    of `git log -p` output. A merge has one entry per parent."""
    entries = []
    for block in log.split(MARK)[1:]:
        head, _, diff = block.partition("\n")
        commit, date, parents, subject = head.split("\x02", 3)
        files, old, new = {}, None, None
        in_header = True
        # Not splitlines(), which also ends a line at a form feed and others.
        for line in diff.split("\n"):
            if line.startswith("diff --git "):
                in_header, old, new = True, None, None
            elif in_header and line.startswith("--- "):
                old = line[4:].split("\t")[0].removeprefix("a/")
            elif in_header and line.startswith("+++ "):
                new = line[4:].split("\t")[0].removeprefix("b/")
            elif line.startswith("@@"):
                in_header = False
            elif not in_header and line[:1] in ("-", "+"):
                count = line[1:].count(text)
                if count:
                    name = old if new == "/dev/null" else new
                    sign = 1 if line[0] == "+" else -1
                    files[name] = files.get(name, 0) + sign * count
        files = {name: net for name, net in files.items() if net}
        entries.append((commit, date, len(parents.split()), subject, files))
    return entries


def verdict(files):
    total = sum(files.values())
    if total == 0:
        return "removed+added"
    return "added" if total > 0 else "removed"


def find(repo, text):
    """-> [(hash, date, what, files, subject)], newest first."""
    # --text, because .gitattributes can tell git to show no lines of a file.
    result = git("log", "--all", "-m", "-p", "--text", "-U0", "--no-color", "--no-ext-diff",
                 "--no-textconv", "--src-prefix=a/", "--dst-prefix=b/",
                 "--date-order", f"--format={MARK}%H%x02%cs%x02%P%x02%s",
                 f"-S{text}", repo=repo)
    if result.returncode:
        sys.exit(f"git log failed:\n{result.stderr.strip()}")
    by_commit = {}
    for commit, date, parents, subject, files in read_log(result.stdout, text):
        if files:
            by_commit.setdefault(commit, []).append(
                (date, parents, subject, files))
    found = []
    for commit, entries in by_commit.items():
        date, parents, subject, files = entries[0]
        # A merge that only brings in a branch differs from one parent. One
        # that changed the text itself differs from all of them.
        if parents > 1 and len(entries) < parents:
            continue
        found.append((commit, date, verdict(files), files, subject))
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(prog="find_change.py",
                                     description=__doc__.split("\n")[0])
    parser.add_argument("--repo", default=".",
                        help="a directory in the repository to search")
    parser.add_argument("text", help="text that was in one line, exactly")
    args = parser.parse_args(argv)
    # A git hook exports these, and they would redirect every git call.
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                 "GIT_COMMON_DIR", "GIT_PREFIX"):
        os.environ.pop(name, None)
    if not args.text.strip() or "\n" in args.text:
        sys.exit("refusing: give text from inside one line")
    if git("rev-parse", "--git-dir", repo=args.repo).returncode:
        sys.exit(f"refusing: {args.repo} is not in a git repository")
    cut = shallow_commits(args.repo)
    found = find(args.repo, args.text)
    for commit, date, what, files, subject in found:
        where = ", ".join(f"{name} ({net:+d})"
                          for name, net in sorted(files.items()))
        if commit in cut:
            what = "history starts here"
        print(f"{commit[:10]} {date} {what}  {where}  {subject}")
    if cut:
        print("this clone is shallow, so older commits are missing; run "
              "`git fetch --unshallow` before you conclude anything",
              file=sys.stderr)
    if not found:
        print("no commit added or removed that text"
              + (" in the history this clone has" if cut else ""),
              file=sys.stderr)
    return 0 if found else 3 if cut else 1


if __name__ == "__main__":
    sys.exit(main())
