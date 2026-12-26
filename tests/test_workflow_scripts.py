import json
import subprocess
import sys
import unittest
from pathlib import Path

from stubtools import Stubs, js, out

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
SHA = "abcdef0123456789abcdef0123456789abcdef01"
NEW = "1111111222222233333334444444555555566666"


def pr(state="OPEN", merge="CLEAN", sha=SHA, branch="feat/x", n=7, base="main", cross=False):
    return {"number": n, "headRefOid": sha, "headRefName": branch, "baseRefName": base,
            "isCrossRepository": cross, "mergeStateStatus": merge, "state": state}


def runs(*pairs):
    return [{"status": s, "conclusion": c} for s, c in pairs]


PR_VIEW = ["gh", "pr", "view"]
RUN_LIST = ["gh", "run", "list"]
LS_REMOTE = ["git", "ls-remote"]


def tip(sha, branch="feat/x"):
    """`git ls-remote origin refs/heads/BRANCH` naming SHA as the branch's tip on the remote."""
    return out(out=f"{sha}\trefs/heads/{branch}\n")


def script(name, args, stubs, cwd=None):
    return subprocess.run([sys.executable, str(SCRIPTS / name), *args], capture_output=True, text=True,
                          env=stubs.env(), cwd=cwd)


class CiWaitTests(unittest.TestCase):
    def wait(self, scenario, *args, tips=(SHA,)):
        # the remote tip of the PR branch; a scenario's own ls-remote rule comes first and wins
        s = Stubs(scenario + [{"match": LS_REMOTE, "outputs": [tip(sha) for sha in tips]}])
        r = script("ci_wait.py", ["7", "--interval", "0", *args], s)
        return r, s

    def test_success_and_clean_exits_0(self):
        r, _ = self.wait([{"match": PR_VIEW, "outputs": [js(pr())]},
                          {"match": RUN_LIST, "outputs": [js(runs(("completed", "success")))]}])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.split(), ["abcdef0", "completed", "success", "CLEAN"])

    def test_failure_exits_1_and_says_so(self):
        r, _ = self.wait([{"match": PR_VIEW, "outputs": [js(pr(merge="UNSTABLE"))]},
                          {"match": RUN_LIST, "outputs": [js(runs(("completed", "failure")))]}])
        self.assertEqual(r.returncode, 1)
        self.assertIn("abcdef0 completed failure", r.stdout)

    def test_success_but_not_clean_exits_1(self):
        r, _ = self.wait([{"match": PR_VIEW, "outputs": [js(pr(merge="BEHIND"))]},
                          {"match": RUN_LIST, "outputs": [js(runs(("completed", "success")))]}])
        self.assertEqual(r.returncode, 1)
        self.assertIn("BEHIND", r.stdout)

    def test_one_failing_run_among_several_fails(self):
        r, _ = self.wait([{"match": PR_VIEW, "outputs": [js(pr())]},
                          {"match": RUN_LIST, "outputs": [js(runs(("completed", "success"), ("completed", "cancelled")))]}])
        self.assertEqual(r.returncode, 1)

    def test_waits_through_in_progress_then_succeeds(self):
        r, s = self.wait([{"match": PR_VIEW, "outputs": [js(pr(merge="UNKNOWN")), js(pr())]},
                          {"match": RUN_LIST, "outputs": [js([]), js(runs(("in_progress", None))),
                                                          js(runs(("completed", "success")))]}])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertGreaterEqual(len([c for c in s.calls() if c[:3] == RUN_LIST]), 3)

    def test_unknown_merge_state_after_success_keeps_polling(self):
        r, _ = self.wait([{"match": PR_VIEW, "outputs": [js(pr(merge="UNKNOWN")), js(pr())]},
                          {"match": RUN_LIST, "outputs": [js(runs(("completed", "success")))]}])
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_timeout_is_nonzero(self):
        r, _ = self.wait([{"match": PR_VIEW, "outputs": [js(pr())]},
                          {"match": RUN_LIST, "outputs": [js(runs(("in_progress", None)))]}],
                         "--timeout", "0.2")
        self.assertEqual(r.returncode, 2)
        self.assertIn("timed out", r.stderr)

    def test_gh_failure_is_nonzero(self):
        r, _ = self.wait([{"match": PR_VIEW, "outputs": [out(1, err="no pull request found")]}])
        self.assertEqual(r.returncode, 2)
        self.assertIn("no pull request", r.stderr)

    def test_closed_pr_fails(self):
        r, _ = self.wait([{"match": PR_VIEW, "outputs": [js(pr(state="MERGED"))]},
                          {"match": RUN_LIST, "outputs": [js(runs(("completed", "success")))]}])
        self.assertEqual(r.returncode, 1)

    def test_run_list_beyond_ghs_default_limit_is_requested(self):
        # gh truncates `run list` at its default; a failing run past the cutoff
        # must not read as green. The stub answers truncated unless the call
        # carries --limit, mimicking gh.
        truncated = js(runs(*[("completed", "success")] * 20))
        full = js(runs(*[("completed", "success")] * 20, ("completed", "failure")))
        r, s = self.wait([
            {"match": RUN_LIST + ["--commit", SHA, "--limit"], "outputs": [full]},
            {"match": RUN_LIST, "outputs": [truncated]},
            {"match": PR_VIEW, "outputs": [js(pr())]},
        ])
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("completed failure", r.stdout)
        self.assertTrue(any(c[:7] == ["gh", "run", "list", "--commit", SHA, "--limit", "100"]
                            for c in s.calls()))

    def test_follows_a_new_head_commit(self):
        r, s = self.wait([{"match": PR_VIEW, "outputs": [js(pr(sha=SHA, merge="BLOCKED")), js(pr(sha=NEW))]},
                          {"match": RUN_LIST + ["--commit", SHA], "outputs": [js(runs(("in_progress", None)))]},
                          {"match": RUN_LIST + ["--commit", NEW], "outputs": [js(runs(("completed", "success")))]}],
                         tips=(SHA, NEW))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.startswith("1111111"))

    # issue #112: right after a push, GitHub can still report the previous head as the PR's,
    # with that head's green run; the branch's tip on the remote is already the new commit
    def test_stale_pr_head_with_green_run_is_not_success(self):
        r, s = self.wait([{"match": PR_VIEW, "outputs": [js(pr(sha=SHA)), js(pr(sha=NEW))]},
                          {"match": RUN_LIST + ["--commit", SHA], "outputs": [js(runs(("completed", "success")))]},
                          {"match": RUN_LIST + ["--commit", NEW], "outputs": [js(runs(("completed", "success")))]}],
                         tips=(NEW,))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.startswith("1111111"), r.stdout)
        self.assertIn("abcdef0", r.stderr)   # the stale head was seen and waited past, not hidden

    def test_stale_pr_head_with_red_run_is_not_failure(self):
        # a red run on the previous head says nothing about the pushed one
        r, _ = self.wait([{"match": PR_VIEW, "outputs": [js(pr(sha=SHA, merge="UNSTABLE")), js(pr(sha=NEW))]},
                          {"match": RUN_LIST + ["--commit", SHA], "outputs": [js(runs(("completed", "failure")))]},
                          {"match": RUN_LIST + ["--commit", NEW], "outputs": [js(runs(("completed", "success")))]}],
                         tips=(NEW,))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_pr_head_that_never_catches_up_times_out(self):
        r, _ = self.wait([{"match": PR_VIEW, "outputs": [js(pr(sha=SHA))]},
                          {"match": RUN_LIST, "outputs": [js(runs(("completed", "success")))]}],
                         "--timeout", "0.2", tips=(NEW,))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("1111111", r.stderr)

    def test_expect_sha_is_used_instead_of_the_remote_tip(self):
        r, s = self.wait([{"match": PR_VIEW, "outputs": [js(pr(sha=SHA)), js(pr(sha=NEW))]},
                          {"match": RUN_LIST, "outputs": [js(runs(("completed", "success")))]}],
                         "--expect-sha", NEW[:7], tips=(SHA,))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.startswith("1111111"), r.stdout)
        self.assertEqual([c for c in s.calls() if c[:2] == LS_REMOTE], [])

    def test_expect_sha_that_is_not_hex_is_refused(self):
        r, s = self.wait([{"match": PR_VIEW, "outputs": [js(pr())]},
                          {"match": RUN_LIST, "outputs": [js(runs(("completed", "success")))]}],
                         "--expect-sha", "HEAD", "--timeout", "0.2")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertEqual([c for c in s.calls() if c[:1] == ["gh"]], [])

    def test_branch_missing_on_the_remote_fails_closed(self):
        r, _ = self.wait([{"match": PR_VIEW, "outputs": [js(pr())]},
                          {"match": RUN_LIST, "outputs": [js(runs(("completed", "success")))]},
                          {"match": LS_REMOTE, "outputs": [out(rc=2)]}])
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("feat/x", r.stderr)

    def test_remote_tip_is_read_for_the_pr_head_branch(self):
        r, s = self.wait([{"match": PR_VIEW, "outputs": [js(pr())]},
                          {"match": RUN_LIST, "outputs": [js(runs(("completed", "success")))]}])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(["git", "ls-remote", "origin", "refs/heads/feat/x"], s.calls())

    def test_default_target_is_current_branch(self):
        s = Stubs([{"match": ["git", "branch"], "outputs": [out(out="feat/x\n")]},
                   {"match": LS_REMOTE, "outputs": [tip(SHA)]},
                   {"match": PR_VIEW, "outputs": [js(pr())]},
                   {"match": RUN_LIST, "outputs": [js(runs(("completed", "success")))]}])
        r = script("ci_wait.py", ["--interval", "0"], s)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(["gh", "pr", "view", "feat/x"], [c[:4] for c in s.calls()])


if __name__ == "__main__":
    unittest.main()
