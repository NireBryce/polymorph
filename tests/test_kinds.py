"""src/polymorph/kinds.py: the one list of kinds, and the modules that read it.

The paths are pinned here on purpose: a change to what polymorph reads or moves in a
repository is a trust decision, and it should fail a test that names the old value."""
import dataclasses
import tempfile
import unittest
from pathlib import Path, PurePosixPath

from polymorph import adopt, inventory, kinds, reader_claude


class KindsTableTests(unittest.TestCase):
    def test_every_kind_has_a_known_treatment_and_safe_relative_sources(self):
        self.assertEqual(len({kind.name for kind in kinds.KINDS}), len(kinds.KINDS))
        for kind in kinds.KINDS:
            self.assertIn(kind.treatment, kinds.TREATMENTS, kind.name)
            self.assertTrue(kind.sources, kind.name)
            for source in kind.sources:
                path = PurePosixPath(source.path)
                self.assertFalse(path.is_absolute(), source)
                self.assertNotIn("..", path.parts, source)
                self.assertIn(source.shape, (kinds.FILE, kinds.DIR), source)
                if source.store is not None:
                    self.assertNotIn("..", PurePosixPath(source.store).parts, source)

    def test_only_memory_files_and_rules_are_moved_into_the_store(self):
        self.assertEqual({kind.name for kind in kinds.KINDS for source in kind.sources if source.store is not None},
                         {"memory", "rules"})
        self.assertTrue(all(source.store for name in ("memory", "rules") for source in kinds.kind_named(name).sources))

    def test_the_paths_polymorph_reads_are_the_ones_it_always_read(self):
        self.assertEqual(reader_claude.SETTINGS, ".agents/settings.json")
        self.assertEqual(reader_claude.HOOKS_DIR, ".agents/hooks")
        self.assertEqual(
            {kind.name: [source.path for source in kind.sources] for kind in kinds.KINDS},
            {"settings": [".agents/settings.json"], "hooks": [".agents/hooks"], "skills": [".agents/skills"],
             "rules": [".claude/rules", ".agents/rules"], "memory": ["AGENTS.md", "CLAUDE.md"],
             "claude_dir": [".claude"]})


class ReadersOfTheListTests(unittest.TestCase):
    def test_the_inventory_covers_exactly_the_discover_and_report_kinds_in_order(self):
        self.assertEqual(inventory.KINDS, ("skills", "rules", "memory", "claude_dir"))
        self.assertEqual([field.name for field in dataclasses.fields(inventory.Inventory)], list(inventory.KINDS))
        self.assertEqual(inventory.CAP_KEYS, inventory.KINDS)

    def test_adopt_moves_the_memory_files_then_the_rules(self):
        self.assertEqual(adopt.CANDIDATES, (
            ("memory", "AGENTS.md", "AGENTS.md"),
            ("memory", "CLAUDE.md", "CLAUDE.md"),
            ("rules", ".claude/rules", "rules/claude"),
            ("rules", ".agents/rules", "rules/agents"),
        ))

    def test_the_inventory_finds_one_item_per_source_of_every_kind(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            for name in (".agents/skills/alpha/SKILL.md", ".claude/rules/one.md", ".agents/rules/two.md",
                         "AGENTS.md", ".claude/settings.local.json"):
                (repo / name).parent.mkdir(parents=True, exist_ok=True)
                (repo / name).write_text("x\n")
            (repo / "CLAUDE.md").symlink_to("AGENTS.md")
            found = inventory.read_inventory(repo)
            self.assertEqual([item.path for item in found.skills], [".agents/skills/alpha"])
            self.assertEqual([item.path for item in found.rules], [".claude/rules/one.md", ".agents/rules/two.md"])
            self.assertEqual([(item.path, item.target) for item in found.memory],
                             [("AGENTS.md", None), ("CLAUDE.md", "AGENTS.md")])
            self.assertEqual(sorted(item.path for item in found.claude_dir), [".claude/rules", ".claude/settings.local.json"])


if __name__ == "__main__":
    unittest.main()
