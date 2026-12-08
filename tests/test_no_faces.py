#!/usr/bin/env python3
"""Fixture test for no_faces.py: each kind of face it exists to catch, and
the lookalikes in code and prose it must leave alone.

Run: python3 tests/test_no_faces.py
"""
import pathlib
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = pathlib.Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import no_faces  # noqa: E402


class FacesIn(unittest.TestCase):
    def assert_one_face(self, line, face):
        self.assertEqual(no_faces.faces_in(line), [face], line)

    def test_catches_kaomoji(self):
        for face in ["(◕‿◕)", "(´・ω・`)", "ಠ_ಠ", "┻━┻", "(╥﹏╥)", "ヽ(°〇°)ﾉ"]:
            self.assert_one_face(f"pleased {face} ok", face)

    def test_catches_table_flip_as_two_tokens(self):
        self.assertEqual(no_faces.faces_in("(╯°□°)╯︵ ┻━┻"),
                         ["(╯°□°)╯︵", "┻━┻"])

    def test_catches_shrug(self):
        self.assert_one_face("dunno ¯\\_(ツ)_/¯", "¯\\_(ツ)_/¯")

    def test_catches_ascii_faces(self):
        for face in [":)", ":-(", ";D", ":P", ":/", ":3", "^_^", "^^",
                     ">_<", "o_O", "-_-", "T_T", "<3", "XD"]:
            self.assert_one_face(f"done {face}", face)
            self.assert_one_face(f"{face} done", face)
            self.assert_one_face(f"done {face}.", face)

    def test_leaves_code_and_prose_alone(self):
        for line in [
            "see https://example.com/a",
            "f = x: (y)",
            "echo ${foo:-bar}",
            "  ];",
            "for x in y; do:",
            "temp 40°C and 3·4",
            "a → b — c",
            "arr[i:]",
            "C:\\Users",
            "regex [^_^]",
            "x ^ y",
            "version 0.0 on port 80",
            "result = f(a);",
        ]:
            self.assertEqual(no_faces.faces_in(line), [], line)

    def test_allow_marker_skips_the_line(self):
        self.assertEqual(no_faces.faces_in(":) no-faces: allow"), [])


class Message(unittest.TestCase):
    def run_message(self, text):
        with tempfile.NamedTemporaryFile("w", suffix=".txt",
                                         encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            return subprocess.run(
                [sys.executable, str(SCRIPTS / "no_faces.py"), "message",
                 handle.name], capture_output=True, text=True)

    def test_fails_on_a_face_in_the_message(self):
        result = self.run_message("fix: the thing (◕‿◕)\n\nbody\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("(◕‿◕)", result.stdout)

    def test_skips_git_comment_lines(self):
        result = self.run_message("fix: the thing\n# :) a comment\n")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_passes_the_pr_disclosure_emoji(self):
        result = self.run_message("🤖 Co-written by an LLM agent\n\n## Summary\n")
        self.assertEqual(result.returncode, 0, result.stdout)


class Check(unittest.TestCase):
    def test_reports_a_file_with_a_face(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "page.md"
            path.write_text("fine\nnot fine ^_^\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPTS / "no_faces.py"), "check",
                 str(path)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn(":2: ^_^", result.stdout)

    def test_skips_its_own_exempt_files(self):
        self.assertEqual(no_faces.cmd_check(sorted(no_faces.EXEMPT)), 0)


if __name__ == "__main__":
    unittest.main()
