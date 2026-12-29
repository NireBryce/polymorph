#!/usr/bin/env python3
"""Fixture tests for the agent hooks in .agents/hooks/ and the git hook
.githooks/commit-msg.

Ported from NireBryce/nixos-configs `flake/scripts/tests/test_guards.py`
(2026-12-08, at fce92a56), the classes for the hooks this repo took:
git-guard, session-start, commit-msg, plus the missing-jq and wiring
checks. Issue numbers in comments are that repo's.

A guard that stops matching fails silently, so every shape below is a
regression pin, not a spec: what must trip, what must pass, and the exact
verdict field the harness reads. Each hook runs with synthetic stdin JSON
against throwaway git repos; each runs again with jq off PATH (it must warn,
not allow silently). The wiring checks pin that every hook script on disk
is referenced by .agents/settings.json and executable, and the reverse.

Needs bash, git and jq. Without jq or bash the module skips with a note:
the hooks are repo tooling in bash and jq, not part of the polymorph
package, which stays standard library only.

Run by `just guards-test` (in `just preflight`), not `just test`: this
directory has no __init__.py, so `unittest discover -s tests` does not enter
it. Every case runs real bash, jq and git, about a minute serially, which
would double `just test`. CI runs preflight on a runner that has jq.
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest

# The fixtures commit in throwaway repos. Ignore the developer's global and
# system git config, so a signing setup cannot fail every `git commit` below.
# Set per call (GIT_ENV), not on os.environ: other test modules share it.
GIT_ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

REPO = pathlib.Path(__file__).resolve().parents[2]
HOOKS = REPO / ".agents" / "hooks"
GIT_HOOKS = REPO / ".githooks"
SETTINGS = REPO / ".agents" / "settings.json"
HOOK_REF = r"\.agents/hooks/[\w-]+(?:\.sh|tooluse\.py)"

TOOLS_PRESENT = all(shutil.which(tool) for tool in ("bash", "git", "jq"))
SKIP_REASON = "needs bash, git and jq on PATH (the hooks are bash and jq)"


def hook_scripts():
    return [*HOOKS.glob("*.sh"), *HOOKS.glob("*-pretooluse.py"),
            *HOOKS.glob("*-posttooluse.py")]


def hook_env():
    """GIT_ENV without the harness markers a guard reads, so the fixtures do
    not depend on which harness ran this test."""
    return {name: value for name, value in GIT_ENV.items()
            if not name.startswith("JUST_") and name not in ("ZCODE_PROJECT_DIR", "GUARD_ASK_ENFORCED")}


def run_guard(script, payload):
    """Run a guard hook with synthetic stdin; return parsed stdout JSON or
    None. Fails the calling test if the script exits non-zero: a guard that
    errors is a guard that no longer runs."""
    proc = subprocess.run(
        ["bash", str(script)], input=json.dumps(payload).encode(),
        capture_output=True, timeout=60, env=hook_env())
    if proc.returncode != 0:
        raise AssertionError(
            f"{script.name} exited {proc.returncode} -- a guard that errors "
            f"is a guard that no longer runs. stderr:\n"
            f"{proc.stderr.decode(errors='replace')}")
    out = proc.stdout.decode()
    return json.loads(out) if out.strip() else None


def zcode_payload(payload):
    """A hook payload as ZCode builds it: its camelCase event fields ride
    along beside the snake_case ones."""
    return {**payload, "hookEventName": payload.get("hook_event_name",
                                                    "PreToolUse"),
            "transcriptPath": "/tmp/zcode-transcript.jsonl"}


def zcode_env():
    """The environment as ZCode presents it to a hook: ZCODE_PROJECT_DIR set."""
    env = hook_env()
    env["ZCODE_PROJECT_DIR"] = str(REPO)
    return env


def run_hook_raw(script, payload, env=None, cwd=None):
    """Run a hook; return (returncode, stdout text)."""
    proc = subprocess.run(
        ["bash", str(script)], input=json.dumps(payload).encode(),
        capture_output=True, timeout=60, env=env if env is not None else hook_env(), cwd=cwd)
    return proc.returncode, proc.stdout.decode()


def make_repo(prefix="guard-repo-"):
    """A throwaway git repo with one commit; caller removes it."""
    repo = pathlib.Path(tempfile.mkdtemp(prefix=prefix))
    git(repo, "-c", "init.defaultBranch=main", "init", "-q")
    (repo / "tracked.txt").write_text("a\n")
    git(repo, "add", "tracked.txt")
    git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit",
        "-q", "-m", "init")
    return repo


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          capture_output=True, text=True, env=GIT_ENV).stdout


def bash_payload(command, cwd=None):
    return {"tool_name": "Bash", "tool_input": {"command": command},
            "cwd": str(cwd or REPO)}


def model_context(out):
    """What reaches the model: hookSpecificOutput.additionalContext.
    systemMessage is shown only to the human (and dropped by ZCode for
    PreToolUse)."""
    hso = (out or {}).get("hookSpecificOutput", {})
    return hso.get("additionalContext", "") if hso.get(
        "hookEventName") == "PreToolUse" else ""


@unittest.skipUnless(TOOLS_PRESENT, SKIP_REASON)
class GuardCase(unittest.TestCase):
    def assertAsk(self, script, command, needle=None, cwd=None):
        out = run_guard(script, bash_payload(command, cwd))
        decision = (out or {}).get("hookSpecificOutput", {}).get(
            "permissionDecision")
        self.assertEqual(
            decision, "ask",
            f"{script.name} did not ask for confirmation on: {command!r}\n"
            f"stdout was: {out}")
        if needle:
            text = " ".join(filter(None, [
                (out or {}).get("systemMessage", ""),
                (out or {}).get("hookSpecificOutput", {}).get(
                    "permissionDecisionReason", "")]))
            self.assertIn(needle, text)
        return out

    def assertDeny(self, script, command, needle=None, cwd=None):
        out = run_guard(script, bash_payload(command, cwd))
        hso = (out or {}).get("hookSpecificOutput", {})
        self.assertEqual(
            hso.get("permissionDecision"), "deny",
            f"{script.name} did not deny: {command!r}\nstdout was: {out}")
        # A deny travels with a systemMessage so the human sees it too.
        self.assertTrue((out or {}).get("systemMessage"))
        if needle:
            self.assertIn(needle, hso.get("permissionDecisionReason", ""))
        return out

    def assertZcodeDeny(self, script, command, needle=None, cwd=None):
        """#458: the same guard as ZCode would run it (ZCODE_PROJECT_DIR
        set), where the must-hold asks return deny. Also pins that the
        reason rides additionalContext -- the one channel known to reach
        a ZCode model (systemMessage is dropped there for PreToolUse)."""
        rc, raw = run_hook_raw(script, zcode_payload(bash_payload(command, cwd)),
                               zcode_env())
        self.assertEqual(rc, 0)
        out = json.loads(raw) if raw.strip() else None
        hso = (out or {}).get("hookSpecificOutput", {})
        self.assertEqual(
            hso.get("permissionDecision"), "deny",
            f"{script.name} did not deny under ZCode: {command!r}\n"
            f"stdout was: {out}")
        self.assertTrue((out or {}).get("systemMessage"))
        if needle:
            self.assertIn(needle, hso.get("permissionDecisionReason", ""))
        self.assertTrue(model_context(out),
                        f"{script.name} deny carries no additionalContext")
        return out

    def assertPass(self, script, command, cwd=None):
        out = run_guard(script, bash_payload(command, cwd))
        decision = (out or {}).get("hookSpecificOutput", {}).get(
            "permissionDecision")
        self.assertIsNone(
            decision,
            f"{script.name} flagged a command that should pass: "
            f"{command!r}\nstdout was: {out}")


@unittest.skipUnless(TOOLS_PRESENT, SKIP_REASON)
class GitGuardPreToolUse(GuardCase):
    script = HOOKS / "git-guard-pretooluse.sh"

    def test_ask_reaches_the_model(self):
        out = self.assertAsk(self.script, "git push --force origin x")
        self.assertIn("force push", model_context(out))

    def test_force_push_trips(self):
        self.assertAsk(self.script, "git push -f origin main")

    def test_force_long_form_trips(self):
        self.assertAsk(self.script, "git push --force origin experimental")

    def test_force_with_lease_passes(self):
        self.assertPass(self.script, "git push --force-with-lease origin main")

    def test_push_delete_trips(self):
        self.assertAsk(self.script, "git push origin --delete some-branch")

    def test_push_colon_refspec_trips(self):
        self.assertAsk(self.script, "git push origin :some-branch")

    def test_push_mirror_trips(self):
        self.assertAsk(self.script, "git push --mirror origin")

    # Tier 1: reset --hard / checkout . / clean -f / forced checkout+switch
    # decide on `git status --porcelain` in the target repo, not the string.

    STATE_CHECKED = ("git reset --hard", "git reset --hard HEAD",
                     "git checkout .", "git checkout -- .",
                     "git checkout -f main", "git switch --discard-changes main",
                     "git clean -fd")

    def repo(self):
        repo = make_repo("git-guard-")
        self.addCleanup(shutil.rmtree, repo, ignore_errors=True)
        return repo

    def test_clean_tree_allows_silently(self):
        # The ship skill's `reset --hard origin/experimental` recovery after
        # `git branch <b>` has nothing to lose on a clean tree.
        repo = self.repo()
        for cmd in self.STATE_CHECKED:
            self.assertIsNone(run_guard(self.script, bash_payload(cmd, repo)),
                              cmd)

    def test_dirty_tracked_denies_with_paths(self):
        # The #182 shape: someone else's uncommitted edit in the tree.
        repo = self.repo()
        (repo / "tracked.txt").write_text("changed\n")
        for cmd in self.STATE_CHECKED[:-1]:
            out = self.assertDeny(self.script, cmd, "tracked.txt", cwd=repo)
            self.assertIn("Ask the user",
                          out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_many_dirty_paths_still_denies(self):
        # The path listing is cut to 21 lines by `head`. With enough output
        # (long names, over ~4KB) head exits while grep is still writing,
        # grep takes SIGPIPE, and under `set -eo pipefail` the hook exited 141
        # instead of answering. A handful of short paths never reached it.
        repo = self.repo()
        names = [f"dirty-{index:03d}-" + "x" * 90 + ".txt" for index in range(120)]
        for dirty_name in names:
            (repo / dirty_name).write_text("a\n")
        git(repo, "add", ".")
        git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q",
            "-m", "many files")
        for dirty_name in names:
            (repo / dirty_name).write_text("b\n")
        for _ in range(3):  # the race is timing-dependent; the data is not
            out = self.assertDeny(self.script, "git reset --hard",
                                  "(120 dirty paths in all)", cwd=repo)
            reason = out["hookSpecificOutput"]["permissionDecisionReason"]
            self.assertIn("dirty-000-", reason)       # the listing's start
            self.assertNotIn("dirty-119-", reason)    # cut at 21 lines

    def test_untracked_only(self):
        # reset --hard leaves untracked files alone (-uno); clean deletes
        # exactly them.
        repo = self.repo()
        (repo / "scratch.txt").write_text("x\n")
        self.assertIsNone(run_guard(self.script,
                                    bash_payload("git reset --hard", repo)))
        self.assertDeny(self.script, "git clean -fd", "scratch.txt", cwd=repo)

    def test_clean_ignores_tracked_changes(self):
        repo = self.repo()
        (repo / "tracked.txt").write_text("changed\n")
        self.assertIsNone(run_guard(self.script,
                                    bash_payload("git clean -f", repo)))

    def test_clean_x_counts_ignored(self):
        repo = self.repo()
        (repo / ".gitignore").write_text("result\n")
        git(repo, "add", ".gitignore")
        git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit",
            "-q", "-m", "ignore")
        (repo / "result").write_text("x\n")
        self.assertIsNone(run_guard(self.script,
                                    bash_payload("git clean -fd", repo)))
        self.assertDeny(self.script, "git clean -fdx", "result", cwd=repo)

    def test_git_C_and_cd_pick_the_repo(self):
        # The payload cwd is clean; the command targets the dirty repo.
        clean, dirty = self.repo(), self.repo()
        (dirty / "tracked.txt").write_text("changed\n")
        self.assertDeny(self.script, f"git -C {dirty} reset --hard", cwd=clean)
        self.assertDeny(self.script, f"cd {dirty} && git reset --hard",
                        cwd=clean)
        self.assertIsNone(run_guard(self.script, bash_payload(
            f"git -C {clean} reset --hard", dirty)))

    def test_unmodeled_shapes_never_allow_silently(self):
        # Shapes outside the plain cd/git grammar: the target repo is
        # unknown, and unknown is not clean, so each must at least ask.
        # The dirty repo's path holds a space, so `cd '<path>'` is one of
        # the shapes the bare-cd regex can't read.
        clean, dirty = self.repo(), self.repo()
        (dirty / "tracked.txt").write_text("changed\n")
        spaced = dirty.parent / f"{dirty.name} sp"
        dirty.rename(spaced)
        self.addCleanup(shutil.rmtree, spaced, ignore_errors=True)
        for cmd in (
            f"(cd '{spaced}' && git reset --hard)",
            f"{{ cd '{spaced}'; git reset --hard; }}",
            f"cd '{spaced}' && git reset --hard",
            f"git --git-dir='{spaced}/.git' --work-tree='{spaced}' reset --hard",
            f"git -c core.x=y -C '{spaced}' reset --hard",
            f"git -C='{spaced}' reset --hard",
            f"pushd '{spaced}'; git reset --hard",
            "bash -c 'git reset --hard'",
            f"sh -c \"cd '{spaced}' && git reset --hard\"",
            f"GIT_DIR='{spaced}/.git' git reset --hard",
            # More shapes outside the grammar.
            f"cd '{spaced}' & git reset --hard",
            f"if true; then cd '{spaced}' && git reset --hard; fi",
            f"if cd '{spaced}'; then git reset --hard; fi",
            f"for x in 1; do cd '{spaced}'; git reset --hard; done",
            f"cd '{spaced}'; \\git reset --hard",
            f"cd '{spaced}'; /usr/bin/git reset --hard",
            f"g=git; cd '{spaced}'; $g reset --hard",
            f"cd '{spaced}'; $(which git) reset --hard",
            f"alias g=git; cd '{spaced}'; g reset --hard",
            # A shell-option line is plain, but it does not make a later
            # unreadable cd readable, and a set that carries more than
            # option flags is outside the grammar.
            f"set -e\ncd '{spaced}'\ngit reset --hard",
            f"set -e $(cd '{spaced}'); git reset --hard",
            f"set -- '{spaced}'; cd \"$1\"; git reset --hard",
        ):
            out = run_guard(self.script, bash_payload(cmd, clean))
            decision = (out or {}).get("hookSpecificOutput", {}).get(
                "permissionDecision")
            self.assertIn(decision, ("ask", "deny"),
                          f"allowed silently: {cmd!r}\nstdout was: {out}")
        # git takes a unique prefix of --hard; the dirty tree must still deny.
        self.assertDeny(self.script, "git reset --har", "tracked.txt",
                        cwd=spaced)

    def test_plain_shapes_on_clean_tree_still_pass(self):
        # The whitelist must not tax the flows it exists to allow.
        repo = self.repo()
        for cmd in ("git reset --hard origin/experimental",
                    f"cd {repo} && git reset --hard",
                    "git fetch origin && git reset --hard origin/experimental",
                    f"git -C {repo} checkout -- .",
                    "git status --short\ngit reset --hard HEAD~0",
                    # AGENTS.md asks for `set -e` first in a multi-step
                    # command; a shell-option line does not move the repo
                    "set -e\ngit reset --hard origin/experimental",
                    f"set -euo pipefail\ncd {repo}\ngit reset --hard",
                    "set -o pipefail; git status; git checkout -- .",
                    "set -e && set +x && git reset --hard"):
            self.assertIsNone(run_guard(self.script, bash_payload(cmd, repo)),
                              cmd)

    def test_unresolvable_dir_asks(self):
        # `cd "$W"` can't be resolved without running the shell: unknown is
        # not clean, so it falls back to the ask.
        self.assertAsk(self.script, 'cd "$W" && git reset --hard',
                       "git status --short", cwd=self.repo())

    def test_not_a_repo_asks(self):
        directory = pathlib.Path(tempfile.mkdtemp(prefix="git-guard-norepo-"))
        self.addCleanup(shutil.rmtree, directory, ignore_errors=True)
        self.assertAsk(self.script, "git reset --hard", cwd=directory)

    def test_deny_outranks_ask(self):
        repo = self.repo()
        (repo / "tracked.txt").write_text("changed\n")
        self.assertDeny(self.script,
                        "git reset --hard && git push -f origin x", cwd=repo)

    def test_clean_tree_still_asks_for_other_patterns(self):
        # Allowing the reset must not swallow a force push later in the line.
        self.assertAsk(self.script,
                       "git reset --hard && git push -f origin x",
                       cwd=self.repo())

    def test_inherited_git_dir_ignored(self):
        # An inherited GIT_DIR retargets git (a lesson from nixos-configs). The hook
        # clears it, so the status is the target repo's, not GIT_DIR's.
        clean, dirty = self.repo(), self.repo()
        (dirty / "tracked.txt").write_text("changed\n")
        env = {**os.environ, "GIT_DIR": str(clean / ".git")}
        rc, out = run_hook_raw(self.script,
                               bash_payload("git reset --hard", dirty), env)
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out)["hookSpecificOutput"]
                         ["permissionDecision"], "deny")

    def test_inherited_git_dir_on_clean_tree_asks(self):
        # The command inherits GIT_DIR and acts on the repo it names, so a
        # clean status elsewhere doesn't verify it.
        repo = self.repo()
        for var in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            env = {**os.environ, var: str(repo / ".git")}
            rc, out = run_hook_raw(self.script,
                                   bash_payload("git reset --hard", repo), env)
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(out)["hookSpecificOutput"]
                             ["permissionDecision"], "ask", var)
            # Commands with nothing to discard stay silent.
            rc, out = run_hook_raw(self.script,
                                   bash_payload("git status", repo), env)
            self.assertEqual((rc, out.strip()), (0, ""), var)

    # Path-scoped tier 1: checkout [<tree-ish>] [--] <paths>, rm -f.

    def dirty_repo(self):
        """Repo with tracked.txt modified and a clean second file, other.txt."""
        repo = self.repo()
        (repo / "other.txt").write_text("o\n")
        git(repo, "add", "other.txt")
        git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit",
            "-q", "-m", "other")
        (repo / "tracked.txt").write_text("changed\n")
        return repo

    def test_checkout_paths_on_dirty_path_denies(self):
        repo = self.dirty_repo()
        for cmd in ("git checkout -- tracked.txt",
                    "git checkout HEAD -- tracked.txt",
                    "git checkout HEAD tracked.txt",
                    "git checkout tracked.txt other.txt",
                    "git checkout --theirs tracked.txt",
                    "git checkout -- ./", "git checkout -- :/",
                    "git checkout main .", "git checkout main -- .",
                    "git rm -f tracked.txt", "git rm -rf .",
                    "git rm --force -- tracked.txt"):
            self.assertDeny(self.script, cmd, "tracked.txt", cwd=repo)

    def test_checkout_paths_on_clean_path_passes(self):
        # Another file being dirty doesn't block discarding a clean one.
        repo = self.dirty_repo()
        for cmd in ("git checkout -- other.txt",
                    "git checkout HEAD -- other.txt",
                    "git checkout main other.txt",
                    "git rm -f other.txt"):
            self.assertIsNone(run_guard(self.script, bash_payload(cmd, repo)),
                              cmd)

    def test_checkout_paths_unplain_pathspec_checks_whole_tree(self):
        repo = self.dirty_repo()
        self.assertDeny(self.script, "git checkout -- *", "tracked.txt",
                        cwd=repo)
        # Clean tree: still not a silent allow, since `*` is outside the
        # plain grammar.
        self.assertAsk(self.script, "git checkout -- *", cwd=self.repo())

    def test_checkout_from_treeish_counts_overwritten_untracked(self):
        # An untracked file that exists in the tree-ish is overwritten; one
        # that doesn't is left alone.
        repo = self.repo()
        git(repo, "checkout", "-q", "-b", "side")
        (repo / "new.txt").write_text("side\n")
        git(repo, "add", "new.txt")
        git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit",
            "-q", "-m", "side")
        git(repo, "checkout", "-q", "main")
        (repo / "new.txt").write_text("mine\n")
        self.assertDeny(self.script, "git checkout side -- new.txt",
                        "new.txt", cwd=repo)
        self.assertDeny(self.script, "git checkout side .", "new.txt", cwd=repo)
        self.assertIsNone(run_guard(self.script, bash_payload(
            "git checkout side -- tracked.txt", repo)))

    def test_branch_reset_existing_asks(self):
        repo = self.repo()
        git(repo, "branch", "other")
        for cmd in ("git checkout -B other", "git checkout -B other main",
                    "git switch -C other", "git switch --force-create other",
                    f"git -C {repo} switch -C other"):
            self.assertAsk(self.script, cmd, "already exists", cwd=repo)
        for cmd in ("git checkout -B fresh", "git switch -C fresh main"):
            self.assertIsNone(run_guard(self.script, bash_payload(cmd, repo)),
                              cmd)
        # Repo unknown: can't tell, so ask.
        self.assertAsk(self.script, 'cd "$W" && git checkout -B fresh', cwd=repo)

    def test_everyday_commands_untouched(self):
        # Even with a dirty tree, these lose nothing and must stay silent.
        repo = self.dirty_repo()
        for cmd in ("git checkout main", "git checkout -b x",
                    "git checkout -b y origin/experimental",
                    "git switch -c z", "git stash", "git stash -u",
                    "git stash push -m wip", "git stash pop",
                    "git rm --cached tracked.txt", "git rm -r --cached .",
                    "git rm other.txt", "git status", "git checkout -",
                    "git branch -d x", "git read-tree HEAD",
                    "git commit -m 'checkout a b'",
                    "git log --grep checkout main other"):
            self.assertIsNone(run_guard(self.script, bash_payload(cmd, repo)),
                              cmd)

    def test_pathspec_from_file_targets_whole_tree(self):
        # Either spelling: the whole tree is checked, and the option's value
        # (here naming the clean other.txt, or a branch) is neither a
        # pathspec nor a tree-ish.
        repo = self.dirty_repo()
        (repo / "list.txt").write_text("other.txt\n")
        for cmd in ("git checkout --pathspec-from-file=list.txt",
                    "git checkout --pathspec-from-file list.txt",
                    "git checkout --pathspec-from-file other.txt",
                    "git checkout --pathspec-from-file main",
                    "git checkout HEAD --pathspec-from-file=list.txt",
                    "git rm -f --pathspec-from-file=list.txt",
                    "git rm -f --pathspec-from-file other.txt",
                    "git restore --pathspec-from-file=list.txt",
                    "git restore --pathspec-from-file list.txt"):
            self.assertDeny(self.script, cmd, "tracked.txt", cwd=repo)
        clean_repo = self.repo()
        (clean_repo / "list.txt").write_text("tracked.txt\n")
        for cmd in ("git restore --pathspec-from-file=list.txt",
                    "git restore --staged --pathspec-from-file=list.txt"):
            self.assertAsk(self.script, cmd, cwd=clean_repo)
        for cmd in ("git checkout --pathspec-from-file=list.txt",
                    "git checkout --pathspec-from-file list.txt",
                    "git rm -f --pathspec-from-file list.txt"):
            self.assertIsNone(run_guard(self.script, bash_payload(cmd, clean_repo)),
                              cmd)

    def test_checkout_from_treeish_counts_overwritten_ignored(self):
        # An ignored file that exists in the tree-ish is overwritten too;
        # one that doesn't is left alone.
        repo = self.repo()
        (repo / ".gitignore").write_text("gen.txt\n*.log\n")
        git(repo, "add", ".gitignore")
        git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit",
            "-q", "-m", "ignore")
        git(repo, "checkout", "-q", "-b", "side")
        (repo / "gen.txt").write_text("side\n")
        git(repo, "add", "-f", "gen.txt")
        git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit",
            "-q", "-m", "side")
        git(repo, "checkout", "-q", "main")
        (repo / "junk.log").write_text("x\n")
        self.assertIsNone(run_guard(self.script, bash_payload(
            "git checkout side .", repo)))
        (repo / "gen.txt").write_text("mine\n")
        self.assertDeny(self.script, "git checkout side -- gen.txt",
                        "gen.txt", cwd=repo)
        self.assertDeny(self.script, "git checkout side .", "gen.txt", cwd=repo)
        self.assertIsNone(run_guard(self.script, bash_payload(
            "git checkout side -- tracked.txt", repo)))

    def test_checkout_single_word_not_a_commit_is_a_path(self):
        repo = self.dirty_repo()
        (repo / "sub").mkdir()
        (repo / "sub" / "a.txt").write_text("a\n")
        git(repo, "add", "sub")
        git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit",
            "-q", "-m", "sub")
        (repo / "sub" / "a.txt").write_text("changed\n")
        for cmd, needle in (("git checkout tracked.txt", "tracked.txt"),
                            ("git checkout sub", "sub/a.txt"),
                            ("git checkout ./", "tracked.txt"),
                            ("git checkout :/", "tracked.txt"),
                            ("git checkout *.txt", "tracked.txt")):
            self.assertDeny(self.script, cmd, needle, cwd=repo)
        # A clean path, or a word that resolves as a commit, passes.
        for cmd in ("git checkout other.txt", "git checkout main",
                    "git checkout HEAD~0", "git checkout -"):
            self.assertIsNone(run_guard(self.script, bash_payload(cmd, repo)),
                              cmd)
        # A glob is outside the plain grammar: never a silent allow.
        self.assertAsk(self.script, "git checkout *.txt", cwd=self.repo())
        # Repo unknown: can't tell a branch from a path.
        self.assertAsk(self.script, 'cd "$W" && git checkout main', cwd=repo)

    def test_status_runs_without_fsmonitor(self):
        # A repo-configured fsmonitor program never runs from the guard.
        repo = self.repo()
        marker = repo.parent / f"{repo.name}-fsmonitor-ran"
        hook = repo.parent / f"{repo.name}-fsmonitor.sh"
        hook.write_text(f"#!/bin/sh\ntouch {marker}\nexit 1\n")
        hook.chmod(0o755)
        self.addCleanup(lambda: hook.unlink(missing_ok=True))
        self.addCleanup(lambda: marker.unlink(missing_ok=True))
        git(repo, "config", "core.fsmonitor", str(hook))
        git(repo, "status", "--porcelain")
        self.assertTrue(marker.exists(), "fixture: fsmonitor not invoked")
        marker.unlink()
        for cmd in ("git reset --hard", "git checkout tracked.txt",
                    "git checkout main -- tracked.txt", "git rm -f tracked.txt",
                    "git checkout -B other"):
            run_guard(self.script, bash_payload(cmd, repo))
            self.assertFalse(marker.exists(), cmd)

    def test_rm_f_is_not_clean_f(self):
        # The op is read from git's subcommand position, not from a word.
        repo = self.repo()
        (repo / "clean.txt").write_text("c\n")
        git(repo, "add", "clean.txt")
        git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit",
            "-q", "-m", "clean")
        self.assertIsNone(run_guard(self.script, bash_payload(
            "git rm -f clean.txt", repo)))
        (repo / "scratch.txt").write_text("x\n")
        self.assertIsNone(run_guard(self.script, bash_payload(
            "git rm -f clean.txt", repo)))
        self.assertDeny(self.script, "git clean -f", "scratch.txt", cwd=repo)
        (repo / "clean.txt").write_text("changed\n")
        self.assertDeny(self.script, "git rm -f clean.txt", "clean.txt",
                        cwd=repo)

    def test_branch_force_existing_asks(self):
        repo = self.repo()
        git(repo, "branch", "other")
        for cmd in ("git branch -f other", "git branch -f other main",
                    "git branch --force other HEAD", "git branch -M main other",
                    "git branch -C other", "git branch -m -f main other"):
            self.assertAsk(self.script, cmd, "already exists", cwd=repo)
        self.assertAsk(self.script, "git branch -d -f other", cwd=repo)
        for cmd in ("git branch -f fresh", "git branch -M fresh",
                    "git branch -m other2", "git branch fresh2",
                    "git branch -d other"):
            self.assertIsNone(run_guard(self.script, bash_payload(cmd, repo)),
                              cmd)

    def test_read_tree_update_asks(self):
        repo = self.repo()
        for cmd in ("git read-tree -u --reset HEAD", "git read-tree -m -u HEAD",
                    "git read-tree -mu HEAD"):
            self.assertAsk(self.script, cmd, "read-tree -u", cwd=repo)
        for cmd in ("git read-tree HEAD", "git read-tree -m HEAD"):
            self.assertIsNone(run_guard(self.script, bash_payload(cmd, repo)),
                              cmd)

    def test_stash_then_drop_asks(self):
        # stash -u alone only moves work into a stash; dropping it is what
        # loses it, and that already asks.
        self.assertAsk(self.script, "git stash -u && git stash drop")

    def test_branch_capital_d_trips(self):
        self.assertAsk(self.script, "git branch -D stale-branch")

    def test_branch_lowercase_d_passes(self):
        # The ship skill's routine post-merge cleanup.
        self.assertPass(self.script, "git branch -d merged-branch")

    def test_stash_drop_trips(self):
        self.assertAsk(self.script, "git stash drop stash@{0}")

    def test_restore_dot_trips(self):
        # The modern spelling of `checkout -- .` -- added 2026-09-29; the
        # original hook covered only the checkout spelling.
        self.assertAsk(self.script, "git restore .", cwd=self.repo())

    def test_restore_worktree_flag_trips(self):
        repo = self.repo()
        self.assertAsk(self.script, "git restore --worktree .", cwd=repo)
        self.assertAsk(self.script, "git restore -w some-file.txt", cwd=repo)

    def test_restore_staged_dot_asks(self):
        # `--staged .` only unstages, but it trips anyway. The original
        # carve-out negated a whole-command `--staged` grep, which leaked
        # across `&&`: `git restore --staged file1 && git restore .` and
        # `git restore . && echo --staged` both suppressed the ask (found
        # in review, 2026-09-29). Telling the safe dot form apart needs
        # segment-scoped parsing the hook deliberately doesn't do, and
        # over-asking is the safe direction for an ask.
        self.assertAsk(self.script, "git restore --staged .")

    def test_restore_staged_single_file_passes(self):
        # No dot target: content-preserving and narrow, same granularity
        # as `checkout -- <file>`.
        self.assertPass(self.script, "git restore --staged some-file.txt")

    def test_restore_combined_line_asks(self):
        # A `--staged` earlier in the line must not suppress a destructive
        # restore later in it. The dot-target regex is segment-scoped
        # ([^;|&]*), so the second restore's bare dot is still visible.
        self.assertAsk(self.script,
                       "git restore --staged file1 && git restore .",
                       cwd=self.repo())
        self.assertAsk(self.script, "git restore . && echo --staged",
                       cwd=self.repo())

    def test_restore_is_decided_by_the_state_of_its_paths(self):
        # The same as `git checkout -- <file>`: a file without changes passes.
        repo = self.dirty_repo()
        self.assertPass(self.script, "git restore other.txt", cwd=repo)
        for cmd in ("git restore tracked.txt", "git restore .",
                    "git restore --source HEAD tracked.txt"):
            self.assertDeny(self.script, cmd, "tracked.txt", cwd=repo)

    def test_worktree_remove_force_trips(self):
        self.assertAsk(self.script, "git worktree remove --force /tmp/wt-x")

    def test_worktree_remove_plain_passes(self):
        self.assertPass(self.script, "git worktree remove /tmp/wt-x")

    def test_path_containing_guard_words_passes(self):
        # `restore` and `remove` are anchored to a following space/EOL so
        # they are read as verbs, never as path fragments.
        self.assertPass(self.script,
                        "git add docs/restore-notes/remove-me/restore-root/"
                        "README.md && git commit -m x")

    def test_ask_travels_with_systemMessage(self):
        # The #182 rationale in the hook's own header: permissionDecision
        # "ask" is a silent no-op under an auto permission mode, while
        # systemMessage always reaches the transcript. Pin that both
        # travel together on a destructive-git ask.
        out = self.assertAsk(self.script, "git push -f origin main")
        self.assertIn("DESTRUCTIVE GIT COMMAND",
                      (out or {}).get("systemMessage", ""))

    # --- #458: the same asks under ZCode ----------------------------------
    # ZCode treats permissionDecision "ask" as allow, so every tier-2 ask
    # except the two routine steps returns deny when ZCODE_PROJECT_DIR is
    # set. The ask tests above run without it (run_guard strips it),
    # pinning Claude Code's ask-everywhere side of the split.

    def test_zcode_hardens_must_hold_asks_to_deny(self):
        repo = self.repo()
        git(repo, "branch", "other")
        for cmd in ("git push -f origin main",
                    "git push --mirror origin",
                    "git branch -D stale-branch",
                    "git stash drop stash@{0}",
                    "git restore .",
                    "git read-tree -u --reset HEAD",
                    "git checkout -B other",
                    'cd "$W" && git reset --hard'):
            out = self.assertZcodeDeny(self.script, cmd, cwd=repo)
            self.assertIn(
                "run it by hand",
                out["hookSpecificOutput"]["permissionDecisionReason"], cmd)

    def test_ask_capability_overrides_the_sniffing(self):
        # An adapter exports GUARD_ASK_ENFORCED; it wins over payload
        # sniffing in both directions.
        cmd = "git push -f origin main"
        env = {name: entry for name, entry in zcode_env().items() if name != "ZCODE_PROJECT_DIR"}
        for value, want in (("0", "deny"), ("1", "ask")):
            for payload in (bash_payload(cmd), zcode_payload(bash_payload(cmd))):
                rc, raw = run_hook_raw(self.script, payload,
                                       {**env, "GUARD_ASK_ENFORCED": value})
                self.assertEqual(rc, 0)
                got = json.loads(raw)["hookSpecificOutput"]["permissionDecision"]
                self.assertEqual(got, want, f"{value} {payload.keys()}")

    def test_zcode_keeps_the_routine_two_as_ask(self):
        # ship's post-merge cleanup and use-a-worktree's teardown have a
        # routine documented flow: under ZCode they stay advisory, the
        # reason still reaching the model as context (#456).
        for cmd in ("git push origin --delete some-branch",
                    "git worktree remove --force /tmp/wt-x"):
            rc, raw = run_hook_raw(self.script, zcode_payload(bash_payload(cmd)),
                                   zcode_env())
            self.assertEqual(rc, 0)
            out = json.loads(raw)
            hso = out["hookSpecificOutput"]
            self.assertEqual(hso["permissionDecision"], "ask", cmd)
            self.assertIn("DESTRUCTIVE GIT COMMAND", out["systemMessage"])
            self.assertTrue(model_context(out), cmd)

    def test_zcode_routine_exception_needs_a_single_command(self):
        for cmd in ("git push origin --delete foo && git branch -D bar",
                    "git push origin --delete foo; git reset --hard origin/x",
                    "git push origin --delete experimental",
                    "git push origin :main",
                    "git push origin --delete 'main'",
                    'git push origin --delete "experimental"',
                    "git worktree remove --force /tmp/wt-x && git stash clear"):
            self.assertZcodeDeny(self.script, cmd)

    def test_inherited_zcode_env_does_not_flip_claude_code(self):
        # A Claude Code session started from a ZCode terminal inherits
        # ZCODE_PROJECT_DIR; its snake_case payload keeps asks as asks.
        rc, raw = run_hook_raw(self.script,
                               bash_payload("git branch -D stale-branch"),
                               zcode_env())
        self.assertEqual(json.loads(raw)["hookSpecificOutput"]
                         ["permissionDecision"], "ask")

    def test_zcode_tier1_deny_unchanged(self):
        # Tier 1 denied before #458 and must not be downgraded to an ask
        # by the new decision logic.
        repo = self.repo()
        (repo / "tracked.txt").write_text("changed\n")
        rc, raw = run_hook_raw(self.script,
                               zcode_payload(bash_payload("git reset --hard", repo)),
                               zcode_env())
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(raw)["hookSpecificOutput"]
                         ["permissionDecision"], "deny")

    def test_benign_commands_pass(self):
        for cmd in ("git status -sb", "git add -A", "git log --oneline -5",
                    "just build"):
            self.assertPass(self.script, cmd)


@unittest.skipUnless(TOOLS_PRESENT, SKIP_REASON)
class CommitMsgHook(unittest.TestCase):
    script = GIT_HOOKS / "commit-msg"

    def run_hook(self, message):
        fd, path = tempfile.mkstemp(suffix=".msg")
        os.close(fd)
        pathlib.Path(path).write_text(message)
        try:
            subprocess.run(["bash", str(self.script), path], check=True,
                           capture_output=True, timeout=30, cwd=REPO)
            return pathlib.Path(path).read_text()
        finally:
            os.unlink(path)

    def test_model_name_trailer_is_corrected(self):
        # 82 wrong "Sonnet 5" and 54 wrong "Opus 5" trailers in the log --
        # an agent cannot verify which model executes it, so the hook fixes
        # the shape instead of trusting the writer.
        out = self.run_hook("subject\n\nCo-Authored-By: Claude Sonnet 5 "
                            "<claude@anthropic.com>\n")
        self.assertIn("Co-Authored-By: Claude\n", out)
        self.assertNotIn("Sonnet", out)
        self.assertNotIn("anthropic.com", out)

    def test_harness_default_trailer_is_corrected(self):
        # Claude Code's default when attribution.commit is unset: lowercase
        # key, email. settings.json sets it now; this is the backstop.
        out = self.run_hook("subject\n\nCo-authored-by: Claude "
                            "<claude@anthropic.com>\n")
        self.assertIn("Co-Authored-By: Claude\n", out)
        self.assertNotIn("anthropic.com", out)

    def test_canonical_trailer_untouched(self):
        msg = "subject\n\nCo-Authored-By: Claude\n"
        self.assertEqual(self.run_hook(msg), msg)

    def test_non_claude_trailer_passes_through(self):
        msg = "subject\n\nCo-Authored-By: ZCode\n"
        self.assertEqual(self.run_hook(msg), msg)

    def test_a_wrong_trailer_beside_the_canonical_one_is_corrected(self):
        out = self.run_hook("subject\n\nCo-Authored-By: Claude\n"
                            "Co-Authored-By: Claude Opus 5 <claude@anthropic.com>\n")
        self.assertEqual(out, "subject\n\nCo-Authored-By: Claude\n")

    def test_a_tree_without_the_checker_uses_the_one_beside_the_hook(self):
        scratch = make_repo("no-checker-")
        self.addCleanup(shutil.rmtree, scratch, ignore_errors=True)
        message = scratch / "message"
        for text, status in (("subject\n", 0), ("subject ^_^\n", 1)):  # no-faces: allow
            message.write_text(text)
            proc = subprocess.run(["bash", str(self.script), str(message)], cwd=scratch,
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(proc.returncode, status, proc.stderr)

    def test_body_untouched(self):
        msg = "subject\n\nBody text.\n"
        self.assertEqual(self.run_hook(msg), msg)

    def test_face_in_message_is_refused(self):
        fd, path = tempfile.mkstemp(suffix=".msg")
        os.close(fd)
        self.addCleanup(os.unlink, path)
        pathlib.Path(path).write_text("subject ^_^\n")  # no-faces: allow
        proc = subprocess.run(["bash", str(self.script), path], capture_output=True,
                              text=True, timeout=30, cwd=REPO)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("^_^", proc.stderr)  # no-faces: allow


def path_without_jq():
    """A PATH holding symlinks to every tool the hooks use except jq --
    jq usually shares a directory with the rest (/run/current-system/sw/
    bin), so dropping a whole directory from PATH can't isolate it."""
    directory = pathlib.Path(tempfile.mkdtemp(prefix="nojq-"))
    for tool in ("bash", "cat", "git", "grep", "sed", "awk", "head", "wc",
                 "env", "dirname", "hostname", "uname", "python3"):
        found = shutil.which(tool)
        if found:
            (directory / tool).symlink_to(found)
    return directory


@unittest.skipUnless(shutil.which("bash") and shutil.which("git"), "needs bash and git")
class MissingJq(unittest.TestCase):
    """No jq means that a hook in bash cannot read its input. Each must say so in a
    systemMessage (built by hand) and exit 0 -- never allow silently,
    which is what the old `|| true` wiring made of a missing jq."""

    def test_every_hook_warns_without_jq(self):
        directory = path_without_jq()
        self.addCleanup(shutil.rmtree, directory, ignore_errors=True)
        # Run from a scratch repo, never this one: without jq the
        # SessionStart hook can't read .cwd and falls back to
        # CLAUDE_PROJECT_DIR/$PWD -- and it sets core.hooksPath there.
        scratch = make_repo("nojq-cwd-")
        self.addCleanup(shutil.rmtree, scratch, ignore_errors=True)
        env = {**GIT_ENV, "PATH": str(directory),
               "CLAUDE_PROJECT_DIR": str(scratch)}
        payload = {"tool_name": "Bash", "cwd": str(scratch),
                   "tool_input": {"command": "git reset --hard",
                                  "file_path": str(REPO / "README.md")},
                   "tool_response": {"stdout": "", "stderr": ""}}
        for script in sorted(HOOKS.glob("*.sh")):
            if script.name == "git-guard-pretooluse.sh":
                continue  # Written in Python, so it needs no jq.
            with self.subTest(script=script.name):
                rc, out = run_hook_raw(script, payload, env, cwd=scratch)
                self.assertEqual(rc, 0)
                if script.name == "session-start.sh":
                    # SessionStart adds plain stdout to context.
                    self.assertIn("jq not on PATH", out)
                else:
                    self.assertIn("jq not on PATH",
                                  json.loads(out)["systemMessage"])


@unittest.skipUnless(TOOLS_PRESENT, SKIP_REASON)
class SessionStart(unittest.TestCase):
    script = HOOKS / "session-start.sh"

    def context(self, cwd):
        out = run_guard(self.script, {"hook_event_name": "SessionStart",
                                      "source": "startup", "cwd": str(cwd)})
        hso = out["hookSpecificOutput"]
        self.assertEqual(hso["hookEventName"], "SessionStart")
        return hso["additionalContext"]

    def setUp(self):
        self.repo = make_repo("session-start-")
        self.addCleanup(shutil.rmtree, self.repo, ignore_errors=True)
        (self.repo / ".githooks").mkdir()

    def test_reports_state_and_sets_hooks_path(self):
        (self.repo / "tracked.txt").write_text("changed\n")
        ctx = self.context(self.repo)
        for needle in ("hostname:", "branch: main", "main checkout",
                       "dirty paths (git status --porcelain): 1",
                       "git worktree list:", "set it to .githooks"):
            self.assertIn(needle, ctx)
        self.assertEqual(git(self.repo, "config", "core.hooksPath").strip(),
                         ".githooks")
        # Idempotent: the second run reports, doesn't re-set.
        self.assertIn("core.hooksPath: .githooks (", self.context(self.repo))

    def test_says_the_guard_is_bash_only(self):
        ctx = self.context(self.repo)
        self.assertIn("git-guard matches only the Bash tool", ctx)

    def test_absolute_hooks_path_counts_as_wired(self):
        git(self.repo, "config", "core.hooksPath",
            str((self.repo / ".githooks").resolve()))
        ctx = self.context(self.repo)
        self.assertIn("this repo's .githooks", ctx)
        self.assertNotIn("left alone", ctx)

    def test_other_hooks_path_left_alone(self):
        other = pathlib.Path(tempfile.mkdtemp(prefix="other-hooks-"))
        self.addCleanup(shutil.rmtree, other, ignore_errors=True)
        git(self.repo, "config", "core.hooksPath", str(other))
        self.assertIn("left alone", self.context(self.repo))
        self.assertEqual(git(self.repo, "config", "core.hooksPath").strip(),
                         str(other))

    def test_linked_worktree_detected(self):
        wt = pathlib.Path(tempfile.mkdtemp(prefix="session-start-wt-")) / "wt"
        self.addCleanup(shutil.rmtree, wt.parent, ignore_errors=True)
        git(self.repo, "worktree", "add", "-q", str(wt), "-b", "side")
        ctx = self.context(wt)
        self.assertIn("branch: side", ctx)
        self.assertIn("LINKED worktree", ctx)

    def test_reports_behind_origin_experimental(self):
        # #458: a separate clone announces its staleness against the
        # last-fetched ref (ZCode's workspace acted on state this checkout
        # did not have during #448). Only on experimental itself.
        git(self.repo, "switch", "-qc", "experimental")
        git(self.repo, "-c", "user.email=t@t", "-c", "user.name=t",
            "commit", "--allow-empty", "-m", "second")
        git(self.repo, "update-ref", "refs/remotes/origin/experimental",
            "HEAD")
        git(self.repo, "reset", "--hard", "HEAD~1")
        self.assertIn("behind origin/experimental: 1 commit",
                      self.context(self.repo))

    def test_no_behind_line_on_a_feature_branch(self):
        git(self.repo, "-c", "user.email=t@t", "-c", "user.name=t",
            "commit", "--allow-empty", "-m", "second")
        git(self.repo, "update-ref", "refs/remotes/origin/experimental",
            "HEAD")
        git(self.repo, "reset", "--hard", "HEAD~1")
        self.assertNotIn("behind origin/experimental",
                         self.context(self.repo))

    def test_no_behind_line_when_current_or_unfetched(self):
        # Zero behind, and no origin/experimental ref at all: no line.
        self.assertNotIn("behind origin/experimental",
                         self.context(self.repo))
        git(self.repo, "update-ref", "refs/remotes/origin/experimental",
            "HEAD")
        self.assertNotIn("behind origin/experimental",
                         self.context(self.repo))

    def test_outside_a_repo_still_succeeds(self):
        directory = pathlib.Path(tempfile.mkdtemp(prefix="session-start-norepo-"))
        self.addCleanup(shutil.rmtree, directory, ignore_errors=True)
        self.assertIn("not inside a git repo", self.context(directory))


class Wiring(unittest.TestCase):
    """A guard on disk but not in settings.json protects nothing; a
    settings.json entry with no script behind it breaks silently via the
    `|| true`. Keep the two lists equal, and every hook executable."""

    def test_settings_reference_existing_executable_hooks(self):
        config = json.loads(SETTINGS.read_text())
        referenced = []
        for group in config["hooks"].values():
            for entry in group:
                for hook in entry["hooks"]:
                    referenced += re.findall(HOOK_REF, hook["command"])
        self.assertTrue(referenced, "settings.json wires no hooks at all")
        for rel in referenced:
            path = REPO / rel
            self.assertTrue(path.exists(), f"{rel} referenced but missing")
            self.assertTrue(os.access(path, os.X_OK), f"{rel} not executable")

    def test_every_hook_script_is_wired(self):
        config = json.loads(SETTINGS.read_text())
        referenced = set()
        for group in config["hooks"].values():
            for entry in group:
                for hook in entry["hooks"]:
                    referenced |= set(re.findall(HOOK_REF, hook["command"]))
        on_disk = {f".agents/hooks/{path.name}" for path in hook_scripts()}
        self.assertEqual(on_disk, referenced,
                         "a guard exists on disk but is not wired into "
                         "settings.json (or vice versa)")

    def test_no_fail_open_wrappers(self):
        # `2>/dev/null || true` hid every hook failure until 2026-09-29.
        # Exit code and JSON are the decision channel; a crash should show
        # up as a hook error, not vanish.
        config = json.loads(SETTINGS.read_text())
        for group in config["hooks"].values():
            for entry in group:
                for hook in entry["hooks"]:
                    self.assertNotIn("|| true", hook["command"])
                    self.assertNotIn("2>/dev/null", hook["command"])

    def test_attribution_is_canonical(self):
        # The harness-side trailer setting; .githooks/commit-msg is the
        # backstop for other harnesses and a stale settings file.
        config = json.loads(SETTINGS.read_text())
        self.assertEqual(config.get("attribution", {}).get("commit"),
                         "Co-Authored-By: Claude")

    @unittest.skipUnless(shutil.which("bash"), "needs bash")
    def test_every_hook_parses(self):
        for script in [*HOOKS.glob("*.sh"), *GIT_HOOKS.glob("*")]:
            with self.subTest(script=script.name):
                subprocess.run(["bash", "-n", str(script)], check=True,
                               capture_output=True)
        for script in HOOKS.glob("*.py"):
            with self.subTest(script=script.name):
                compile(script.read_text(), str(script), "exec")



@unittest.skipUnless(TOOLS_PRESENT, SKIP_REASON)
class RepoScenarios(unittest.TestCase):
    """.polymorph/basecamp/scenarios.toml replayed against this repo's own
    guard (`polymorph manage scenarios`, issue #136): runs here, where jq is
    known to be present, so preflight covers it."""

    def test_every_hook_scenario_matches(self):
        import contextlib
        import io
        import sys

        sys.path.insert(0, str(REPO / "src"))
        from polymorph.scenarios import run_scenarios

        with contextlib.redirect_stderr(io.StringIO()):
            lines, code = run_scenarios(REPO, "claude")
        self.assertEqual(code, 0, "\n".join(lines))
        self.assertTrue(any(line.startswith("ok    hook  ") for line in lines), lines)


if __name__ == "__main__":
    unittest.main()
