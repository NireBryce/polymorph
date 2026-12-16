"""The skill-load record (issue #135): one JSON line per skill a harness loads.

`config.toml`'s `skill_log` names the file; a mapping's `[skill_load]` table says which
native event and matcher signal a load and where the skill name and session id sit in
the payload. `generate` wires `polymorph record-skill-load` on that event; a mapping
without the table gets a warning instead. The recorder writes the skill name, the
harness, the session id, and a timestamp: never the skill's arguments or the tool
output, so the file can be exported without reading each line.

The recorder never blocks the harness: every fault is one stderr line and exit 0.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from .exprs import lookup

CONFIG_KEY = "skill_log"
MAX_SKILL_LENGTH = 200
# The log path is embedded in a generated shell command line: plain path characters only.
_LOG_PATH = re.compile(r"[A-Za-z0-9._+/-]+")


def check_log_path(value: object) -> str:
    """The `skill_log` value from config.toml, or ValueError: a plain path inside the repo."""
    if not isinstance(value, str) or not value:
        raise ValueError(f"{CONFIG_KEY} must be a non-empty string, got {value!r}")
    if value.startswith("/") or ".." in value.split("/") or not _LOG_PATH.fullmatch(value):
        raise ValueError(f"{CONFIG_KEY} must be a plain relative path inside the repository "
                         f"(letters, digits, . _ + / -), got {value!r}")
    return value


def recorder_command(harness: str, log_path: str) -> str:
    return (f'python3 -m polymorph record-skill-load --harness {harness} -- '
            f'"$CLAUDE_PROJECT_DIR/{log_path}"')


def record_line(table: dict, harness: str, payload: object, now: datetime) -> dict:
    """The line to append, or ValueError when the payload names no skill."""
    if not isinstance(payload, dict):
        raise ValueError("payload is not a JSON object")
    skill = lookup(payload, table["skill"], None)
    if not isinstance(skill, str) or not skill:
        raise ValueError(f"no skill name at {table['skill']!r}")
    session = lookup(payload, table["session"], None) if "session" in table else None
    return {
        "harness": harness,
        "session": session if isinstance(session, str) else None,
        "skill": skill[:MAX_SKILL_LENGTH],
        "ts": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def run(argv: list[str], stdin=None, stderr=None) -> int:
    """`polymorph record-skill-load --harness NAME [--repo DIR] -- LOG`; always exit 0."""
    stdin, stderr = stdin or sys.stdin, stderr or sys.stderr
    parser = argparse.ArgumentParser(prog="polymorph record-skill-load", add_help=False)
    parser.add_argument("--harness", required=True)
    parser.add_argument("--repo", type=Path)
    parser.add_argument("log")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        stderr.write("polymorph record-skill-load: skill load not recorded: usage error\n")
        return 0
    try:
        from .adapter import AdapterError, find_repo, load_mapping

        try:
            repo = (args.repo or find_repo(Path.cwd())).resolve()
            mapping = load_mapping(repo, args.harness)
        except AdapterError as error:
            raise ValueError(str(error)) from error
        table = mapping.get("skill_load")
        if not table:
            raise ValueError(f"mapping {args.harness} has no [skill_load] table")
        try:
            payload = json.loads(stdin.read())
        except json.JSONDecodeError as error:
            raise ValueError(f"payload is not JSON: {error}") from error
        line = record_line(table, args.harness, payload, datetime.now(timezone.utc))
        log = Path(args.log)
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(line) + "\n")
    except Exception as error:  # never block the harness on a logging fault
        stderr.write(f"polymorph record-skill-load: skill load not recorded: {error}\n")
    return 0
