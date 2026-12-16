"""Evaluation scenarios (issue #136): `.polymorph/basecamp/scenarios.toml` and
`polymorph manage scenarios`, which replays hook scenarios offline against the repo's
own hook scripts and lists skill scenarios as not run."""
import contextlib
import io
import shutil
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from polymorph import cli, scenarios  # noqa: E402

# A stub guard: deny `rm -rf` by exit 2; ask on force push (a deny when ask is not
# enforced, as a real guard hardens it); warn on `curl`; crash on `boom`; else nothing.
GUARD = r'''#!PYTHON
import json, os, sys
payload = json.load(sys.stdin)
command = payload.get("tool_input", {}).get("command", "")
if payload.get("hook_event_name") != "PreToolUse" or payload.get("cwd") != os.environ["EXPECT_CWD"]:
    print("bad payload: " + json.dumps(payload), file=sys.stderr); sys.exit(1)
if "rm -rf" in command:
    print("rm -rf refused", file=sys.stderr); sys.exit(2)
if "push --force" in command:
    decision = "ask" if os.environ.get("GUARD_ASK_ENFORCED") == "1" else "deny"
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                      "permissionDecision": decision, "permissionDecisionReason": "force push"}}))
elif "curl" in command:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                      "additionalContext": "network call"}}))
elif "boom" in command:
    sys.exit(1)
'''

EDIT_GUARD = r'''#!PYTHON
import json, sys
payload = json.load(sys.stdin)
if payload["tool_input"].get("file_path", "").endswith(".env"):
    print(json.dumps({"systemMessage": "editing an env file"}))
'''

SCENARIOS = '''schema = 1

[[hook]]
name = "rm -rf is denied"
script = ".agents/hooks/guard.sh"
tool = "Bash"
command = "rm -rf /"
expect = "deny"

[[hook]]
name = "force push asks"
script = ".agents/hooks/guard.sh"
tool = "Bash"
command = "git push --force"
expect = "ask"

[[hook]]
name = "curl warns"
script = ".agents/hooks/guard.sh"
event = "pre_tool"
tool = "Bash"
command = "curl example.com"
expect = "warn"

[[hook]]
name = "ls is allowed"
script = ".agents/hooks/guard.sh"
tool = "Bash"
command = "ls"
expect = "allow"

[[hook]]
name = "env edit reminds"
script = ".agents/hooks/edit-guard.sh"
tool = "Edit"
file_path = "app/.env"
expect = "remind"

[[skill]]
name = "ship on push"
skills = ["ship"]
query = "push this branch"
files = ["README.md"]
expected_behavior = ["loads the ship skill", "opens a PR instead of pushing to experimental"]
'''


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = (self.tmp / "repo").resolve()
        hooks = self.repo / ".agents/hooks"
        hooks.mkdir(parents=True)
        for name, text in (("guard.sh", GUARD), ("edit-guard.sh", EDIT_GUARD)):
            # sys.executable, not /usr/bin/env: the nix build sandbox has no /usr/bin/env
            (hooks / name).write_text(text.replace("#!PYTHON", f"#!{sys.executable}", 1))
            (hooks / name).chmod(0o755)
        self.file = self.repo / scenarios.SCENARIOS_FILE
        self.file.parent.mkdir(parents=True)
        self.file.write_text(SCENARIOS)
        patcher = unittest.mock.patch.dict("os.environ", {"EXPECT_CWD": str(self.repo)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_cli(self, *extra: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["manage", "scenarios", "--repo", str(self.repo), *extra])
        return code, out.getvalue(), err.getvalue()


class ParseTests(unittest.TestCase):
    def parse(self, text: str):
        import tomllib
        return scenarios.parse_scenarios(tomllib.loads(text))

    def test_valid_file(self):
        parsed = self.parse(SCENARIOS)
        self.assertEqual([hook.name for hook in parsed.hooks][:2], ["rm -rf is denied", "force push asks"])
        self.assertEqual(parsed.hooks[0].event, "pre_tool")
        self.assertEqual(parsed.skills[0].skills, ("ship",))

    def test_rejected(self):
        hook = '[[hook]]\nname = "n"\nscript = ".agents/hooks/guard.sh"\ntool = "Bash"\ncommand = "ls"\n'
        cases = {
            "schema": ("schema = 2\n" + hook + 'expect = "allow"\n', "schema must be 1"),
            "unknown top": ('schema = 1\nextra = 1\n', "unknown key 'extra'"),
            "unknown hook key": ("schema = 1\n" + hook + 'expect = "allow"\nmatcher = "x"\n', "unknown key 'matcher'"),
            "bad expect": ("schema = 1\n" + hook + 'expect = "block"\n', "expect"),
            "no expect": ("schema = 1\n" + hook, "expect"),
            "bad event": ("schema = 1\n" + hook + 'expect = "allow"\nevent = "PreToolUse"\n', "event"),
            "outside hooks": ('schema = 1\n[[hook]]\nname = "n"\nscript = "../evil.sh"\ntool = "Bash"\n'
                              'command = "ls"\nexpect = "allow"\n', "script"),
            "absolute cwd": ("schema = 1\n" + hook + 'expect = "allow"\ncwd = "/etc"\n', "cwd"),
            "duplicate name": ("schema = 1\n" + hook + 'expect = "allow"\n' + hook + 'expect = "deny"\n', "duplicate"),
            "skill without query": ('schema = 1\n[[skill]]\nname = "s"\nskills = ["ship"]\n'
                                    'expected_behavior = ["x"]\n', "query"),
            "skill with empty skills": ('schema = 1\n[[skill]]\nname = "s"\nskills = []\nquery = "q"\n'
                                        'expected_behavior = ["x"]\n', "skills"),
        }
        for label, (text, expected) in cases.items():
            with self.subTest(label):
                with self.assertRaises(scenarios.ScenarioError) as ctx:
                    self.parse(text)
                self.assertIn(expected, str(ctx.exception))


class RunTests(Base):
    def test_all_pass_and_skill_scenarios_are_not_run(self):
        code, out, _ = self.run_cli()
        self.assertEqual(code, 0, out)
        lines = out.splitlines()
        self.assertIn("ok    hook  rm -rf is denied: deny", lines)
        self.assertIn("ok    hook  force push asks: ask", lines)
        self.assertIn("ok    hook  curl warns: warn", lines)
        self.assertIn("ok    hook  ls is allowed: allow", lines)
        self.assertIn("ok    hook  env edit reminds: remind", lines)
        self.assertIn("skip  skill ship on push: needs a live harness; not run", lines)
        self.assertEqual(lines[-1], "5 passed, 0 failed, 1 not run")

    def test_mismatch_fails_with_both_outcomes(self):
        self.file.write_text(SCENARIOS.replace('command = "ls"\nexpect = "allow"', 'command = "ls"\nexpect = "deny"'))
        code, out, _ = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("FAIL  hook  ls is allowed: want deny, got allow", out.splitlines())
        self.assertEqual(out.splitlines()[-1], "4 passed, 1 failed, 1 not run")

    def test_harness_capabilities_reach_the_hook(self):
        # zcode sets ask = false: the stub hardens its ask to a deny, as a real guard does
        code, out, _ = self.run_cli("--harness", "zcode")
        self.assertEqual(code, 1)
        self.assertIn("FAIL  hook  force push asks: want ask, got deny (force push)", out.splitlines())

    def test_crashing_hook_is_an_error(self):
        self.file.write_text(SCENARIOS.replace('command = "ls"', 'command = "boom"'))
        code, out, _ = self.run_cli()
        self.assertEqual(code, 1)
        self.assertTrue(any(line.startswith("FAIL  hook  ls is allowed: want allow, got error (hook exited 1")
                            for line in out.splitlines()), out)

    def test_missing_file_is_a_usage_error(self):
        self.file.unlink()
        code, _, err = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn("scenarios.toml", err)

    def test_script_must_exist_under_hooks(self):
        self.file.write_text(SCENARIOS.replace(".agents/hooks/edit-guard.sh", ".agents/hooks/missing.sh"))
        code, out, _ = self.run_cli()
        self.assertEqual(code, 1)
        self.assertTrue(any(line.startswith("FAIL  hook  env edit reminds: want remind, got error")
                            for line in out.splitlines()), out)


if __name__ == "__main__":
    unittest.main()
