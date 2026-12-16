"""The skill-load record (issue #135): a mapping's [skill_load], config.toml's skill_log,
the generated recorder hook, and `polymorph record-skill-load`."""
import io
import json
import shutil
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from polymorph import cli, mapping, skill_load  # noqa: E402
from polymorph.generate import generate  # noqa: E402
from polymorph.resources import MAPPINGS_DIR  # noqa: E402
from polymorph.validate import validate_mapping  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixture_repo"
LOG = ".polymorph/skill-loads.jsonl"
SKILL_LOAD_TABLE = """
[skill_load]
event = "PostToolUse"
matcher = "Skill"
skill = "tool_input.skill"
session = "session_id"
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = self.tmp / "repo"
        shutil.copytree(FIXTURE, self.repo)
        nobuiltin = self.tmp / "nobuiltin"
        nobuiltin.mkdir()
        old = mapping.BUILTIN_DIR
        mapping.BUILTIN_DIR = nobuiltin
        self.addCleanup(setattr, mapping, "BUILTIN_DIR", old)
        self.mappings_dir = self.repo / ".polymorph/basecamp/mappings"
        self.config = self.repo / ".polymorph/basecamp/config.toml"

    def add_skill_load_table(self):
        zcode = self.mappings_dir / "zcode.toml"
        zcode.write_text(zcode.read_text() + SKILL_LOAD_TABLE)

    def set_skill_log(self, value: str):
        self.config.write_text(self.config.read_text() + f"skill_log = {json.dumps(value)}\n")


class ValidateTests(unittest.TestCase):
    def claude_raw(self) -> dict:
        with open(MAPPINGS_DIR / "claude.toml", "rb") as handle:
            return tomllib.load(handle)

    def test_builtin_claude_maps_skill_tool(self):
        raw = self.claude_raw()
        self.assertEqual(raw["skill_load"], {"event": "PostToolUse", "matcher": "Skill",
                                             "skill": "tool_input.skill", "session": "session_id"})
        self.assertEqual(validate_mapping(raw), [])

    def test_unobserved_harnesses_have_no_table(self):
        for name in ("zcode", "gemini"):
            with open(MAPPINGS_DIR / f"{name}.toml", "rb") as handle:
                self.assertNotIn("skill_load", tomllib.load(handle), name)

    def test_bad_tables_rejected(self):
        cases = {
            "unknown key": ({"event": "PostToolUse", "skill": "tool_input.skill", "args": "x"}, "unknown key"),
            "no skill": ({"event": "PostToolUse"}, "skill_load.skill is required"),
            "no event": ({"skill": "tool_input.skill"}, "skill_load.event is required"),
            "code in path": ({"event": "PostToolUse", "skill": "$(id)"}, "dotted path"),
            "bad matcher": ({"event": "PostToolUse", "skill": "tool_input.skill", "matcher": "a;b"}, "matcher"),
            "bad event": ({"event": "Post Tool", "skill": "tool_input.skill"}, "event"),
            "not a table": ("PostToolUse", "must be a table"),
        }
        for label, (table, expected) in cases.items():
            raw = self.claude_raw()
            raw["skill_load"] = table
            with self.subTest(label):
                errors = validate_mapping(raw)
                self.assertTrue(any(expected in error for error in errors), errors)


class GenerateTests(Base):
    def test_recorder_wired_when_mapping_has_table(self):
        self.add_skill_load_table()
        self.set_skill_log(LOG)
        result = generate(self.repo, ["zcode"])[0]
        self.assertEqual(result.warnings, [])
        doc = json.loads((self.repo / ".zcode/config.json").read_text())
        groups = doc["hooks"]["events"]["PostToolUse"]
        recorder = [group for group in groups if group.get("matcher") == "Skill"]
        self.assertEqual(len(recorder), 1)
        self.assertEqual(recorder[0]["hooks"], [{
            "type": "command", "enabled": True,
            "command": f'python3 -m polymorph record-skill-load --harness zcode -- "$CLAUDE_PROJECT_DIR/{LOG}"',
        }])
        # the guard hooks are still there, unchanged
        self.assertTrue(any(group.get("matcher") == "Edit|Write|MultiEdit" for group in groups))

    def test_no_skill_log_no_recorder(self):
        self.add_skill_load_table()
        generate(self.repo, ["zcode"])
        text = (self.repo / ".zcode/config.json").read_text()
        self.assertNotIn("record-skill-load", text)

    def test_mapping_without_table_is_reported(self):
        self.set_skill_log(LOG)
        result = generate(self.repo, ["zcode"])[0]
        self.assertNotIn("record-skill-load", (self.repo / ".zcode/config.json").read_text())
        self.assertTrue(any("skill loads are not recorded" in warning for warning in result.warnings),
                        result.warnings)

    def test_direct_target_notes_that_the_recorder_needs_polymorph(self):
        # a direct target's guard hooks run bare; the recorder alone needs polymorph installed
        zcode = self.mappings_dir / "zcode.toml"
        zcode.write_text(zcode.read_text().replace('template = "claude-like"\n',
                                                   'template = "claude-like"\ndelivery = "direct"\n'))
        self.add_skill_load_table()
        self.set_skill_log(LOG)
        result = generate(self.repo, ["zcode"])[0]
        self.assertTrue(any("python3 -m polymorph" in note for note in result.notes), result.notes)

    def test_adapter_target_has_no_install_note(self):
        self.add_skill_load_table()
        self.set_skill_log(LOG)
        result = generate(self.repo, ["zcode"])[0]
        self.assertFalse(any("python3 -m polymorph" in note for note in result.notes), result.notes)

    def test_check_sees_no_drift_after_generate(self):
        self.add_skill_load_table()
        self.set_skill_log(LOG)
        generate(self.repo, ["zcode"])
        self.assertFalse(generate(self.repo, ["zcode"], check=True)[0].drift)

    def test_bad_log_paths_refused(self):
        for bad in ("/tmp/x.jsonl", "../x.jsonl", "a/../../x", "x;id.jsonl", "$HOME/x", "a b.jsonl", ""):
            self.config.write_text('enabled = ["zcode"]\n' + f"skill_log = {json.dumps(bad)}\n")
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    generate(self.repo, ["zcode"])
        self.config.write_text('enabled = ["zcode"]\nskill_log = 3\n')
        with self.assertRaises(ValueError):
            generate(self.repo, ["zcode"])


class RecorderTests(Base):
    def run_record(self, payload: str, *extra: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        old_stdin, old_stdout, old_stderr = sys.stdin, sys.stdout, sys.stderr
        sys.stdin, sys.stdout, sys.stderr = io.StringIO(payload), out, err
        try:
            code = cli.main(["record-skill-load", "--harness", "zcode", "--repo", str(self.repo),
                             *extra, "--", str(self.repo / LOG)])
        finally:
            sys.stdin, sys.stdout, sys.stderr = old_stdin, old_stdout, old_stderr
        return code, out.getvalue(), err.getvalue()

    def lines(self) -> list[dict]:
        log = self.repo / LOG
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def test_appends_one_line_without_arguments_or_output(self):
        self.add_skill_load_table()
        payload = {"session_id": "s1", "tool_name": "Skill", "cwd": "/repo",
                   "tool_input": {"skill": "ship", "args": "secret args"},
                   "tool_response": {"text": "secret output"}}
        code, out, _ = self.run_record(json.dumps(payload))
        self.assertEqual((code, out), (0, ""))
        self.run_record(json.dumps({**payload, "tool_input": {"skill": "review"}}))
        lines = self.lines()
        self.assertEqual([(line["harness"], line["session"], line["skill"]) for line in lines],
                         [("zcode", "s1", "ship"), ("zcode", "s1", "review")])
        self.assertEqual(set(lines[0]), {"harness", "session", "skill", "ts"})
        self.assertRegex(lines[0]["ts"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertNotIn("secret", (self.repo / LOG).read_text())

    def test_never_blocks(self):
        self.add_skill_load_table()
        for payload in ("not json", "[]", json.dumps({"tool_input": {}}),
                        json.dumps({"tool_input": {"skill": ["x"]}})):
            with self.subTest(payload=payload):
                code, out, err = self.run_record(payload)
                self.assertEqual((code, out), (0, ""))
                self.assertIn("skill load not recorded", err)
        self.assertEqual(self.lines(), [])

    def test_mapping_without_table_records_nothing(self):
        code, out, err = self.run_record(json.dumps({"tool_input": {"skill": "ship"}}))
        self.assertEqual((code, out), (0, ""))
        self.assertIn("[skill_load]", err)
        self.assertEqual(self.lines(), [])

    def test_usage_error_exits_zero(self):
        out, err = io.StringIO(), io.StringIO()
        old_stdout, old_stderr = sys.stdout, sys.stderr
        sys.stdout, sys.stderr = out, err
        try:
            code = cli.main(["record-skill-load", "--bogus"])
        finally:
            sys.stdout, sys.stderr = old_stdout, old_stderr
        self.assertEqual(code, 0)

    def test_long_skill_name_truncated(self):
        self.add_skill_load_table()
        self.run_record(json.dumps({"tool_input": {"skill": "x" * 1000}}))
        self.assertEqual(len(self.lines()[0]["skill"]), skill_load.MAX_SKILL_LENGTH)
        self.assertIsNone(self.lines()[0]["session"])


if __name__ == "__main__":
    unittest.main()
