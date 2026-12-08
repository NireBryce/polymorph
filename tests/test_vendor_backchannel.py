"""scripts/vendor_backchannel.py: copies the backchannel commit flake.lock pins into
vendor/backchannel/, after checking that nix fetched content with the locked hash.
`nix` is a stub on PATH (tests/stubtools.py); nothing here fetches or runs nix."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from stubtools import Stubs, js, out

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "vendor_backchannel.py"
REV = "d6925172aaebd7a4476a19e491fad88bcb9cf1c0"
NAR_HASH = "sha256-xag0xHXuHvmFeddTgDftGmWA5vdWVfdRDW96AVccKfA="
PREFETCH = ["nix", "flake", "prefetch", "--json"]


def lock_with(**overrides):
    locked = {"type": "github", "owner": "NireBryce", "repo": "backchannel", "rev": REV, "narHash": NAR_HASH}
    locked.update(overrides)
    return {"nodes": {"backchannel": {"flake": False, "locked": locked}, "root": {"inputs": {"backchannel": "backchannel"}}},
            "root": "root", "version": 7}


class VendorTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name) / "repo"
        self.repo.mkdir()
        self.source = Path(self._tmp.name) / "store-source"
        self.source.mkdir()
        (self.source / "agent_log.py").write_text("print('pinned tool')\n")
        (self.source / "LICENSE").write_text("license text\n")
        (self.source / "README.md").write_text("not vendored\n")
        self.vendor = self.repo / "vendor" / "backchannel"
        self.write_lock(lock_with())

    def write_lock(self, lock):
        (self.repo / "flake.lock").write_text(json.dumps(lock))

    def run_script(self, *args, prefetch=None):
        answer = prefetch or js({"hash": NAR_HASH, "storePath": str(self.source), "locked": {}, "original": {}})
        stubs = Stubs([{"match": PREFETCH, "outputs": [answer]}], names=("nix",))
        result = subprocess.run([sys.executable, str(SCRIPT), "--repo-root", str(self.repo), *args],
                                capture_output=True, text=True, env=stubs.env())
        return result, stubs.calls()

    def test_copies_the_pinned_files_and_records_the_rev(self):
        result, calls = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.vendor / "agent_log.py").read_text(), "print('pinned tool')\n")
        self.assertEqual((self.vendor / "LICENSE").read_text(), "license text\n")
        self.assertEqual((self.vendor / "REV").read_text(), REV + "\n")
        self.assertFalse((self.vendor / "README.md").exists())
        self.assertEqual(calls, [PREFETCH + [f"github:NireBryce/backchannel/{REV}"]])

    def test_check_passes_on_a_matching_copy_and_writes_nothing(self):
        self.assertEqual(self.run_script()[0].returncode, 0)
        before = {path.name: path.read_bytes() for path in self.vendor.iterdir()}
        result, _ = self.run_script("--check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual({path.name: path.read_bytes() for path in self.vendor.iterdir()}, before)

    def test_check_fails_on_an_edited_copy_or_a_stale_rev(self):
        self.assertEqual(self.run_script()[0].returncode, 0)
        (self.vendor / "agent_log.py").write_text("print('edited by hand')\n")
        result, _ = self.run_script("--check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("agent_log.py", result.stderr)
        self.assertEqual((self.vendor / "agent_log.py").read_text(), "print('edited by hand')\n")
        self.assertEqual(self.run_script()[0].returncode, 0)
        (self.vendor / "REV").write_text("0" * 40 + "\n")
        result, _ = self.run_script("--check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("REV", result.stderr)

    def test_content_with_another_hash_is_refused_and_nothing_is_written(self):
        result, _ = self.run_script(prefetch=js({"hash": "sha256-" + "A" * 43 + "=", "storePath": str(self.source)}))
        self.assertEqual(result.returncode, 2)
        self.assertIn("hash", result.stderr)
        self.assertFalse(self.vendor.exists())

    def test_a_lock_entry_that_is_not_a_plain_github_pin_is_refused_before_nix_runs(self):
        for overrides in ({"rev": "main"}, {"owner": "-x"}, {"repo": "a/b"}, {"type": "path"}, {"narHash": ""}):
            self.write_lock(lock_with(**overrides))
            result, calls = self.run_script()
            self.assertEqual(result.returncode, 2, overrides)
            self.assertEqual(calls, [], overrides)
        self.write_lock({"nodes": {"root": {}}, "root": "root", "version": 7})
        result, calls = self.run_script()
        self.assertEqual(result.returncode, 2)
        self.assertIn("backchannel", result.stderr)

    def test_a_source_missing_a_vendored_file_is_refused(self):
        (self.source / "LICENSE").unlink()
        result, _ = self.run_script()
        self.assertEqual(result.returncode, 2)
        self.assertIn("LICENSE", result.stderr)
        self.assertFalse(self.vendor.exists())

    def test_nix_failing_is_exit_2(self):
        result, _ = self.run_script(prefetch=out(1, err="cannot fetch"))
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot fetch", result.stderr)


class VendoredCopyTests(unittest.TestCase):
    """The copy this repository runs, with this repository's conventions."""

    def test_the_vendored_tool_reads_this_repositorys_config(self):
        root = Path(__file__).resolve().parent.parent
        sys.path.insert(0, str(root / "vendor" / "backchannel"))
        try:
            import agent_log
        finally:
            sys.path.pop(0)
        conventions = agent_log.load_conventions(root)
        # without .agent-log.toml the tool would archive to agent-log/, and check would read an empty archive
        self.assertEqual(conventions.archive_dir, Path("wiki") / "agent-log")
        self.assertIn("the user", conventions.identity_hint)
        self.assertEqual((root / "vendor" / "backchannel" / "REV").read_text().strip(),
                         json.loads((root / "flake.lock").read_text())["nodes"]["backchannel"]["locked"]["rev"])


if __name__ == "__main__":
    unittest.main()
