#!/usr/bin/env python3
"""self_check.py counts a gap only when git tracks the file (issue #133).

Run: python3 tests/test_self_check.py
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import self_check  # noqa: E402

LOCAL_GAP = {"harness": "zcode", "kind": "claude_dir", "path": ".claude/settings.local.json", "reason": "unsupported"}
TRACKED_GAP = {"harness": "zcode", "kind": "claude_dir", "path": ".claude/settings.json", "reason": "unsupported"}


class OnlyTracked(unittest.TestCase):
    def test_drops_a_gap_in_an_untracked_file(self):
        tracked = {".claude/settings.json"}
        self.assertEqual(self_check.only_tracked([LOCAL_GAP, TRACKED_GAP], tracked), [TRACKED_GAP])

    def test_keeps_a_gap_in_a_tracked_file(self):
        self.assertEqual(self_check.only_tracked([TRACKED_GAP], {".claude/settings.json"}), [TRACKED_GAP])

    def test_keeps_a_gap_on_a_directory_holding_a_tracked_file(self):
        directory_gap = {**TRACKED_GAP, "path": ".claude/rules"}
        self.assertEqual(self_check.only_tracked([directory_gap], {".claude/rules/a.md"}), [directory_gap])

    def test_keeps_every_gap_when_git_cannot_say(self):
        self.assertEqual(self_check.only_tracked([LOCAL_GAP], None), [LOCAL_GAP])


class TrackedPaths(unittest.TestCase):
    def test_lists_tracked_files_and_not_untracked_ones(self):
        with tempfile.TemporaryDirectory() as scratch:
            repo = Path(scratch)
            git = ["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-C", str(repo)]
            subprocess.run(git + ["init", "-q"], check=True)
            (repo / ".claude").mkdir()
            (repo / ".claude" / "settings.json").write_text("{}")
            (repo / ".claude" / "settings.local.json").write_text("{}")
            subprocess.run(git + ["add", ".claude/settings.json"], check=True)
            original_root = self_check.ROOT
            self_check.ROOT = repo
            try:
                self.assertEqual(self_check.tracked_paths(), {".claude/settings.json"})
            finally:
                self_check.ROOT = original_root


if __name__ == "__main__":
    unittest.main()
