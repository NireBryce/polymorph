#!/usr/bin/env python3
"""Copy the agent log from the backchannel commit flake.lock pins into vendor/backchannel/.

    python3 scripts/vendor_backchannel.py [--check]
    just vendor-backchannel [--check]

To update: `nix flake update backchannel`, then this script; commit flake.lock and
vendor/backchannel/ together. The flake's checks.backchannel-vendored (run by
`just check` and CI) fails while the two disagree.

Reads `nodes.backchannel.locked` from flake.lock, which must be a plain GitHub pin
(owner, repo, a 40-hex rev, a narHash). Asks `nix flake prefetch` for that commit
and refuses content whose hash is not the locked narHash. Then copies VENDORED_FILES
and writes the rev to vendor/backchannel/REV. With --check it writes nothing and
exits 1 when the copy differs. Exit 2: no usable lock entry, nix failed, the hash
differs, or a file is missing from the pinned commit; nothing is written then.

Copies files only: nothing from the lock or the fetched source is run.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INPUT_NAME = "backchannel"
VENDORED_FILES = ("agent_log.py", "LICENSE")
VENDOR_DIR = Path("vendor") / "backchannel"
GITHUB_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
FULL_REV = re.compile(r"[0-9a-f]{40}")
NAR_HASH = re.compile(r"sha256-[A-Za-z0-9+/]{43}=")


class VendorError(Exception):
    pass


def locked_pin(repo_root: Path) -> dict:
    """The backchannel input's locked GitHub pin from flake.lock; VendorError unless it is plain."""
    try:
        lock = json.loads((repo_root / "flake.lock").read_text())
        locked = lock["nodes"][INPUT_NAME]["locked"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise VendorError(f"flake.lock has no locked {INPUT_NAME} input ({error.__class__.__name__}); "
                          f"run nix flake lock") from error
    if locked.get("type") != "github":
        raise VendorError(f"the {INPUT_NAME} input is not a github pin")
    for field, pattern in (("owner", GITHUB_NAME), ("repo", GITHUB_NAME), ("rev", FULL_REV), ("narHash", NAR_HASH)):
        if not isinstance(locked.get(field), str) or not pattern.fullmatch(locked[field]):
            raise VendorError(f"the {INPUT_NAME} input's locked {field} is missing or malformed")
    return locked


def fetched_source(pin: dict) -> Path:
    """The store path nix fetched for the pin, after checking its hash against the lock."""
    reference = f"github:{pin['owner']}/{pin['repo']}/{pin['rev']}"
    try:
        proc = subprocess.run(["nix", "flake", "prefetch", "--json", reference], capture_output=True, text=True)
    except OSError as error:
        raise VendorError(f"cannot run nix: {error}") from error
    if proc.returncode != 0:
        raise VendorError(f"nix flake prefetch failed: {proc.stderr.strip() or proc.stdout.strip()}")
    try:
        answer = json.loads(proc.stdout)
        fetched_hash, store_path = answer["hash"], Path(answer["storePath"])
    except (ValueError, KeyError, TypeError) as error:
        raise VendorError(f"nix flake prefetch: unexpected output ({error.__class__.__name__})") from error
    if fetched_hash != pin["narHash"]:
        raise VendorError(f"the fetched {INPUT_NAME} content has hash {fetched_hash}, not the locked {pin['narHash']}")
    missing = [name for name in VENDORED_FILES if not (store_path / name).is_file()]
    if missing:
        raise VendorError(f"{INPUT_NAME} {pin['rev'][:12]} has no {', '.join(missing)}")
    return store_path


def wanted_contents(source: Path, rev: str) -> dict[str, bytes]:
    contents = {name: (source / name).read_bytes() for name in VENDORED_FILES}
    contents["REV"] = (rev + "\n").encode()
    return contents


def stale_files(vendor_dir: Path, wanted: dict[str, bytes]) -> list[str]:
    return [name for name, data in wanted.items()
            if not (vendor_dir / name).is_file() or (vendor_dir / name).read_bytes() != data]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="write nothing; exit 1 if the copy differs from the pin")
    parser.add_argument("--repo-root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        pin = locked_pin(args.repo_root)
        wanted = wanted_contents(fetched_source(pin), pin["rev"])
    except VendorError as error:
        print(f"vendor-backchannel: {error}; nothing written", file=sys.stderr)
        return 2
    vendor_dir = args.repo_root / VENDOR_DIR
    stale = stale_files(vendor_dir, wanted)
    if args.check:
        if stale:
            print(f"vendor-backchannel: {', '.join(stale)} in {VENDOR_DIR} differ from {INPUT_NAME} "
                  f"{pin['rev'][:12]}; run just vendor-backchannel", file=sys.stderr)
            return 1
        print(f"{VENDOR_DIR} matches {INPUT_NAME} {pin['rev'][:12]}")
        return 0
    vendor_dir.mkdir(parents=True, exist_ok=True)
    for name in stale:
        (vendor_dir / name).write_bytes(wanted[name])
    print(f"{VENDOR_DIR}: {INPUT_NAME} {pin['rev'][:12]}; "
          f"{'updated ' + ', '.join(stale) if stale else 'already current'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
