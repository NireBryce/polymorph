#!/usr/bin/env python3
"""Fixture test for short_names.py: every kind of one-character name it
exists to catch, and the names it must leave alone.

Run: python3 tests/test_short_names.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import short_names  # noqa: E402


def names_in(source):
    return [name for _, name in short_names.find_sites(source)]


class FindSites(unittest.TestCase):
    def test_catches_assignment_loop_and_comprehension_names(self):
        source = (
            "r = 1\n"
            "for p in range(3):\n"
            "    pass\n"
            "values = [m for m in range(3)]\n"
        )
        self.assertEqual(sorted(names_in(source)), ["m", "p", "r"])  # one per name per line

    def test_catches_parameters_and_lambda_parameters(self):
        source = "def run(a, *b, c=1, **d):\n    return lambda e: e\n"
        self.assertEqual(sorted(set(names_in(source))), ["a", "b", "c", "d", "e"])

    def test_catches_except_names(self):
        source = "try:\n    pass\nexcept OSError as e:\n    raise\n"
        self.assertEqual(names_in(source), ["e"])

    def test_catches_function_class_and_import_alias_names(self):
        source = "import json as j\n\n\ndef f():\n    pass\n\n\nclass C:\n    pass\n"
        self.assertEqual(sorted(names_in(source)), ["C", "f", "j"])

    def test_ignores_underscore_and_longer_names(self):
        source = "for _ in range(3):\n    pass\nresult = [item for item in 'ab']\n"
        self.assertEqual(names_in(source), [])

    def test_ignores_letters_in_strings_and_comments(self):
        source = "# r = 1\ntext = 'p = 2'\nf'{text}'\n"
        self.assertEqual(names_in(source), [])

    def test_ignores_attribute_names(self):
        source = "result = point.x + point.y\n"
        self.assertEqual(names_in(source), [])

    def test_catches_names_inside_f_strings(self):
        source = "n = 2\nprint(f'{n}')\n"
        self.assertEqual(names_in(source), ["n", "n"])

    def test_pragma_skips_only_its_line(self):
        source = "x = 1  # short-name: ok\ny = 2\n"
        self.assertEqual(names_in(source), ["y"])

    def test_reports_line_numbers(self):
        self.assertEqual(short_names.find_sites("ok = 1\nr = 2\n"), [(2, "r")])

    def test_syntax_error_propagates(self):
        with self.assertRaises(SyntaxError):
            short_names.find_sites("def (:\n")


class RepoRoot(unittest.TestCase):
    def test_finds_the_worktree_root_when_a_hook_sets_git_dir(self):
        # git runs a linked worktree's hooks with an absolute GIT_DIR and the
        # worktree root as cwd; asked from scripts/, git then calls scripts/ the top level
        with tempfile.TemporaryDirectory() as scratch:
            main_checkout = Path(scratch) / "main"
            worktree = Path(scratch) / "linked"
            git = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
            subprocess.run(git + ["init", "-q", str(main_checkout)], check=True)
            subprocess.run(git + ["-C", str(main_checkout), "commit", "-q", "--allow-empty", "-m", "init"], check=True)
            subprocess.run(git + ["-C", str(main_checkout), "worktree", "add", "-q", str(worktree)], check=True)
            (worktree / "scripts").mkdir()
            shutil.copy(Path(short_names.__file__), worktree / "scripts" / "short_names.py")
            git_dir = subprocess.run(["git", "-C", str(worktree), "rev-parse", "--absolute-git-dir"],
                                     capture_output=True, text=True, check=True).stdout.strip()
            result = subprocess.run(
                [sys.executable, "-c", "import short_names; print(short_names.repo_root())"],
                cwd=worktree, capture_output=True, text=True,
                env={"PATH": os.environ["PATH"], "GIT_DIR": git_dir,
                     "PYTHONPATH": str(worktree / "scripts")})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(Path(result.stdout.strip()).resolve(), worktree.resolve())


if __name__ == "__main__":
    unittest.main()
