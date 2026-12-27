#!/usr/bin/env python3
# Written by `helen.py checks sync` from helen, by [checks] in helen's
# config.toml. Change it there: `helen.py check` fails on an edit here.
"""Fail when a commit has a `Co-Authored-By` trailer for Claude that is not exactly
`Co-Authored-By: Claude`.

  check_trailers.py <range>

An agent cannot find out which model runs it, so a trailer with the name of a model can be
wrong. A git hook can correct the trailer when somebody commits, but only in a clone that
has the hook. This script needs no hook, so CI can run it for the commits of a pull request:
`HEAD^1..HEAD^2` in a checkout of the merge commit that GitHub makes, with its history.

Only trailers for Claude count. The key can have any case, because git ignores the case.
The trailer of another agent or of a person is not checked. A person who is called Claude
has a last name and an email address there. Give a range, and not the whole
history, because older commits cannot be corrected any more.

Exit status: 0, 1 when a trailer is wrong, 2 on wrong use or when git fails.
"""
import re
import subprocess
import sys

CANONICAL = "Co-Authored-By: Claude"
PATTERN = re.compile(
    r"^(?i:co-authored-by):\s+Claude(\s+[^<]*)?(\s*<[^>]*>)?\s*$")
# A last name without a digit or the name of a product, and an address that is not
# Anthropic's.
PERSON = re.compile(
    r"^(?i:co-authored-by):\s+Claude\s+"
    r"(?!.*\b(?:Code|Opus|Sonnet|Haiku|Fable|Instant|AI)\b)[^<\d]*[^<\d\s]\s*"
    r"<(?!.*anthropic\.com>)[^>]+>\s*$")


def bad_trailers(message):
    """Lines of `message` that are a Claude co-author trailer in any form
    other than the canonical one."""
    return [line for line in message.split("\n")
            if PATTERN.match(line) and line != CANONICAL and not PERSON.match(line)]


def commits(rev_range):
    """(sha, subject, full message) for every commit in the range, merges
    included -- a merge commit on a PR branch is that PR's own too."""
    out = subprocess.run(
        ["git", "log", "--no-show-signature", "--format=%H%x00%s%x00%B%x1e", rev_range],
        capture_output=True, text=True)
    if out.returncode != 0:
        sys.stderr.write(out.stderr)
        sys.exit(2)
    for record in out.stdout.split("\x1e"):
        record = record.lstrip("\n")
        if record:
            sha, subject, body = record.split("\x00", 2)
            yield sha, subject, body


def main(argv):
    if len(argv) != 2:
        print("usage: check_trailers.py <range>", file=sys.stderr)
        return 2
    found, count = [], 0
    for sha, subject, body in commits(argv[1]):
        count += 1
        for line in bad_trailers(body):
            found.append((sha, subject, line))
    if found:
        print("Co-Authored-By trailer not in the canonical form "
              f"`{CANONICAL}` (no model name, no email):", file=sys.stderr)
        for sha, subject, line in found:
            print(f"  {sha[:12]} {subject}\n      {line}", file=sys.stderr)
        print("Correct the messages of those commits, and push the branch again.",
              file=sys.stderr)
        return 1
    print(f"trailers ok: {count} commit(s) in {argv[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
