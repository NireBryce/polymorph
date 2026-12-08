"""equip --kinds: a run limited to some kinds writes and reports only those (T15c)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from polymorph import equip

from test_equip import equip_repo
from test_links import run_cli

HOOK_CONFIG = ".claude/settings.json"


class EquipKinds(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = equip_repo(Path(tmp.name).resolve() / "repo")

    def reported_kinds(self, result):
        return {gap.kind for gap in result.gaps} | {kind for kind, _ in result.honoured}

    def test_skills_only_links_skills_and_writes_no_hook_config(self):
        result = equip.equip(self.repo, "claude", kinds=["skills"])
        self.assertEqual([(link.path, link.kind) for link in result.linked], [(".claude/skills", "skills")])
        self.assertFalse((self.repo / "CLAUDE.md").is_symlink())
        self.assertFalse((self.repo / HOOK_CONFIG).exists())
        self.assertEqual(result.written + result.unchanged + result.not_written, [])
        self.assertEqual(self.reported_kinds(result), {"skills"})

    def test_settings_only_writes_the_hook_config_and_links_nothing(self):
        result = equip.equip(self.repo, "claude", kinds=["settings"])
        self.assertTrue((self.repo / HOOK_CONFIG).is_file())
        self.assertEqual(result.linked, [])
        self.assertFalse((self.repo / ".claude/skills").exists())
        self.assertEqual(self.reported_kinds(result), set())

    def test_no_kinds_given_means_every_kind(self):
        result = equip.equip(self.repo, "claude", dry_run=True)
        self.assertEqual(result.written, [HOOK_CONFIG])
        self.assertEqual({link.kind for link in result.linked}, {"skills", "memory"})

    def test_unknown_or_empty_kinds_are_refused(self):
        with self.assertRaisesRegex(equip.EquipError, "unknown kind 'skill'.*skills"):
            equip.equip(self.repo, "claude", kinds=["skill"])
        with self.assertRaisesRegex(equip.EquipError, "at least one kind"):
            equip.equip(self.repo, "claude", kinds=[])
        self.assertFalse((self.repo / HOOK_CONFIG).exists())

    def test_cli_takes_a_comma_separated_list(self):
        code, out, err = run_cli("equip", "--repo", str(self.repo), "--harness", "claude",
                                 "--kinds", "skills,memory", "--dry-run")
        self.assertEqual(code, 0, err)
        self.assertIn("would link .claude/skills", out)
        self.assertIn("would link CLAUDE.md", out)
        self.assertNotIn(HOOK_CONFIG, out)
        code, out, err = run_cli("equip", "--repo", str(self.repo), "--harness", "claude", "--kinds", "bogus")
        self.assertNotEqual(code, 0)
        self.assertIn("unknown kind 'bogus'", err)


if __name__ == "__main__":
    unittest.main()
