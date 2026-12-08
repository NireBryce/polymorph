#!/usr/bin/env python3
"""Wait for CI on a PR's current head commit.

    python3 scripts/ci_wait.py [PR-or-branch] [--expect-sha SHA] [--timeout SECONDS] [--interval SECONDS]
    just ci-wait [PR-or-branch]

Prints `<sha7> <status> <conclusion>` for the workflow runs on the head commit,
then the PR's mergeStateStatus. Exit 0 only when every run on that commit
succeeded and the PR is CLEAN; 1 for a failed run, a PR that is not OPEN, or a
settled merge state other than CLEAN (DIRTY, BEHIND, ...); 2 on timeout or when
gh cannot answer. UNKNOWN, UNSTABLE and BLOCKED are polled until the timeout,
since each can still turn CLEAN. The head commit is read again on every
poll, so a push during the wait is followed, not ignored.

The head GitHub reports is checked against the commit that was pushed: the
PR branch's tip on `origin` (`git ls-remote`, read on every poll), or the sha
given with --expect-sha. Right after a push GitHub can still report the
previous head, with that head's finished runs; while the two differ nothing is
judged and the wait goes on, so neither a green nor a red run on a stale head
decides the exit status.

Needs `gh` and `git` on PATH, run inside the repository (or a worktree of it).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from dataclasses import dataclass

DEFAULT_TIMEOUT = 900.0
DEFAULT_INTERVAL = 15.0
SHA_PREFIX = re.compile(r"[0-9a-f]{7,40}")


class GhError(Exception):
    pass


def gh_json(*args: str):
    proc = subprocess.run(["gh", *args], capture_output=True, text=True)
    if proc.returncode != 0:
        raise GhError(f"gh {' '.join(args[:2])} failed: {proc.stderr.strip() or proc.stdout.strip()}")
    try:
        return json.loads(proc.stdout)
    except ValueError as e:
        raise GhError(f"gh {' '.join(args[:2])}: not JSON ({e})") from e


def current_branch() -> str:
    proc = subprocess.run(["git", "branch", "--show-current"], capture_output=True, text=True)
    name = proc.stdout.strip()
    if proc.returncode != 0 or not name:
        raise GhError("no PR or branch given and the current branch is detached or unknown")
    return name


def remote_tip(branch: str) -> str:
    """The sha of BRANCH on origin, read from git itself rather than GitHub's PR view."""
    proc = subprocess.run(["git", "ls-remote", "origin", f"refs/heads/{branch}"], capture_output=True, text=True)
    fields = proc.stdout.split()
    if proc.returncode != 0 or not fields or not SHA_PREFIX.fullmatch(fields[0]):
        raise GhError(f"could not read the tip of {branch!r} on origin (git ls-remote exit {proc.returncode}"
                      f"{': ' + proc.stderr.strip() if proc.stderr.strip() else ''}); pass --expect-sha")
    return fields[0]


def aggregate(runs: list[dict]) -> tuple[str, str]:
    """Collapse the runs on one commit to (status, conclusion)."""
    if not runs:
        return "none", "-"
    if any(run.get("status") != "completed" for run in runs):
        return "in_progress", "-"
    bad = [run.get("conclusion") or "unknown" for run in runs if run.get("conclusion") != "success"]
    return "completed", (bad[0] if bad else "success")


@dataclass
class Result:
    sha: str
    status: str
    conclusion: str
    merge_state: str
    pr: str
    head_branch: str
    base_branch: str
    cross_repo: bool
    ok: bool
    code: int
    reason: str

    def lines(self) -> str:
        return f"{self.sha[:7]} {self.status} {self.conclusion}\n{self.merge_state}\n"


def snapshot(target: str) -> tuple[dict, str, str]:
    pr = gh_json("pr", "view", target, "--json", "number,headRefOid,headRefName,baseRefName,isCrossRepository,mergeStateStatus,state")
    # --limit past gh's default: a failing run beyond the cutoff must not read as green
    runs = gh_json("run", "list", "--commit", pr["headRefOid"], "--limit", "100",
                   "--json", "status,conclusion")
    status, conclusion = aggregate(runs)
    return pr, status, conclusion


def wait(target: str | None = None, timeout: float = DEFAULT_TIMEOUT,
         interval: float = DEFAULT_INTERVAL, sleep=time.sleep, clock=time.monotonic,
         expect_sha: str | None = None) -> Result:
    if expect_sha is not None and not SHA_PREFIX.fullmatch(expect_sha):
        raise GhError(f"--expect-sha {expect_sha!r} is not 7 to 40 lowercase hex digits")
    target = target or current_branch()
    deadline = clock() + timeout
    while True:
        pr, status, conclusion = snapshot(target)
        merge = pr.get("mergeStateStatus") or "UNKNOWN"
        result_fields = dict(sha=pr["headRefOid"], status=status, conclusion=conclusion, merge_state=merge,
                    pr=str(pr["number"]), head_branch=pr["headRefName"],
                    base_branch=pr.get("baseRefName") or "",
                    # fail closed: anything but an explicit False counts as a fork
                    cross_repo=pr.get("isCrossRepository") is not False)
        if pr.get("state") != "OPEN":
            return Result(**result_fields, ok=False, code=1, reason=f"PR is {pr.get('state')}, not OPEN")
        pushed = expect_sha or remote_tip(pr["headRefName"])
        if not pr["headRefOid"].startswith(pushed):
            # GitHub has not caught up with the push: the runs it shows belong to another commit
            if clock() >= deadline:
                return Result(**result_fields, ok=False, code=2,
                              reason=f"timed out after {timeout:g}s: the PR head is {pr['headRefOid'][:7]}, "
                                     f"not the pushed {pushed[:7]}")
            print(f"{pr['headRefOid'][:7]} is the PR head, {pushed[:7]} was pushed: waiting", file=sys.stderr)
            sleep(interval)
            continue
        if status == "completed" and conclusion != "success":
            return Result(**result_fields, ok=False, code=1, reason=f"CI concluded {conclusion}")
        # a finished run can still leave mergeStateStatus UNKNOWN for a moment: keep polling
        if status == "completed" and merge not in ("UNKNOWN", "UNSTABLE", "BLOCKED"):
            if merge == "CLEAN":
                return Result(**result_fields, ok=True, code=0, reason="")
            return Result(**result_fields, ok=False, code=1, reason=f"mergeStateStatus is {merge}, not CLEAN")
        if clock() >= deadline:
            return Result(**result_fields, ok=False, code=2,
                          reason=f"timed out after {timeout:g}s (status {status}, merge state {merge})")
        print(f"{pr['headRefOid'][:7]} {status} {conclusion} {merge}: waiting", file=sys.stderr)
        sleep(interval)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("target", nargs="?", help="PR number or branch (default: the current branch)")
    parser.add_argument("--expect-sha", metavar="SHA",
                        help="the commit that was pushed (7 to 40 hex digits); "
                             "default: the PR branch's tip on origin, read with git ls-remote")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="seconds (default 900)")
    parser.add_argument("--interval", type=float, default=DEFAULT_INTERVAL, help="seconds between polls")
    args = parser.parse_args(argv)
    try:
        result = wait(args.target, args.timeout, args.interval, expect_sha=args.expect_sha)
    except (GhError, OSError) as e:
        print(f"ci-wait: {e}", file=sys.stderr)
        return 2
    sys.stdout.write(result.lines())
    if not result.ok:
        print(f"ci-wait: not ready: {result.reason}", file=sys.stderr)
    return result.code


if __name__ == "__main__":
    sys.exit(main())
