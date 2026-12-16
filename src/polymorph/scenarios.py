"""Evaluation scenarios (issue #136): does a hook still decide what it should, and which
prompts should load which skill.

`.polymorph/basecamp/scenarios.toml` is data, validated here and never executed:

    schema = 1

    [[hook]]
    name = "force push asks"
    script = ".agents/hooks/git-guard-pretooluse.sh"
    event = "pre_tool"           # canonical event; default pre_tool
    tool = "Bash"                # canonical tool name
    command = "git push --force" # becomes tool_input.command; file_path -> tool_input.file_path
    cwd = "."                    # repo-relative; default the repo root
    expect = "ask"               # allow | ask | deny | warn | remind

    [[skill]]
    name = "ship on push"
    skills = ["ship"]
    query = "push this branch"
    files = ["README.md"]
    expected_behavior = ["loads the ship skill"]

`polymorph manage scenarios` replays each hook scenario offline: it runs the repo's own
hook script (under `.agents/hooks/`, as the adapter does) with a canonical payload and
the `GUARD_*` variables of a harness's mapping, and compares the decision. No model and
no harness runs. Skill scenarios need a live harness, which spends the user's money, so
they are validated and listed as not run.
"""
from __future__ import annotations

import json
import os
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .canon import EVENTS
from .reader_claude import EVENT_MAP, HOOKS_DIR

SCENARIOS_FILE = ".polymorph/basecamp/scenarios.toml"
EXPECTATIONS = ("allow", "ask", "deny", "warn", "remind")
HOOK_KEYS = {"name", "script", "event", "tool", "command", "file_path", "cwd", "expect"}
SKILL_KEYS = {"name", "skills", "query", "files", "expected_behavior"}
NATIVE_EVENT = {canonical: native for native, canonical in EVENT_MAP.items()}
HOOK_TIMEOUT = 60
REASON_LENGTH = 120


class ScenarioError(ValueError):
    pass


@dataclass(frozen=True)
class HookScenario:
    name: str
    script: str
    expect: str
    event: str = "pre_tool"
    tool: str | None = None
    command: str | None = None
    file_path: str | None = None
    cwd: str = "."


@dataclass(frozen=True)
class SkillScenario:
    name: str
    skills: tuple[str, ...]
    query: str
    files: tuple[str, ...]
    expected_behavior: tuple[str, ...]


@dataclass(frozen=True)
class Scenarios:
    hooks: tuple[HookScenario, ...]
    skills: tuple[SkillScenario, ...]


def _relative_inside(value: str) -> bool:
    return not value.startswith("/") and ".." not in value.split("/")


def _string_list(value: object, allow_empty: bool) -> bool:
    return (isinstance(value, list) and (allow_empty or bool(value))
            and all(isinstance(item, str) and item for item in value))


def _hook_errors(where: str, entry: dict) -> list[str]:
    errors = [f"{where}: unknown key {key!r}" for key in sorted(set(entry) - HOOK_KEYS)]
    for key in ("name", "script", "expect"):
        if not isinstance(entry.get(key), str) or not entry.get(key):
            errors.append(f"{where}: {key} is required and must be a non-empty string")
    for key in ("tool", "command", "file_path", "cwd"):
        if key in entry and not isinstance(entry[key], str):
            errors.append(f"{where}: {key} must be a string")
    script = entry.get("script")
    if isinstance(script, str) and not (script.startswith(f"{HOOKS_DIR}/") and _relative_inside(script)):
        errors.append(f"{where}: script must be a path under {HOOKS_DIR}/, got {script!r}")
    if isinstance(entry.get("expect"), str) and entry["expect"] not in EXPECTATIONS:
        errors.append(f"{where}: expect must be one of {', '.join(EXPECTATIONS)}, got {entry['expect']!r}")
    if "event" in entry and entry["event"] not in EVENTS:
        errors.append(f"{where}: event must be one of {', '.join(EVENTS)}, got {entry['event']!r}")
    if isinstance(entry.get("cwd"), str) and not _relative_inside(entry["cwd"]):
        errors.append(f"{where}: cwd must be a path inside the repository, got {entry['cwd']!r}")
    return errors


def _skill_errors(where: str, entry: dict) -> list[str]:
    errors = [f"{where}: unknown key {key!r}" for key in sorted(set(entry) - SKILL_KEYS)]
    for key in ("name", "query"):
        if not isinstance(entry.get(key), str) or not entry.get(key):
            errors.append(f"{where}: {key} is required and must be a non-empty string")
    if not _string_list(entry.get("skills"), allow_empty=False):
        errors.append(f"{where}: skills must be a non-empty list of skill names")
    if not _string_list(entry.get("expected_behavior"), allow_empty=False):
        errors.append(f"{where}: expected_behavior must be a non-empty list of strings")
    if "files" in entry and not _string_list(entry["files"], allow_empty=True):
        errors.append(f"{where}: files must be a list of paths")
    return errors


def parse_scenarios(raw: object) -> Scenarios:
    """Raises ScenarioError listing every problem."""
    if not isinstance(raw, dict):
        raise ScenarioError("scenarios file must be a table")
    errors = [f"unknown key {key!r}" for key in sorted(set(raw) - {"schema", "hook", "skill"})]
    if raw.get("schema") != 1 or isinstance(raw.get("schema"), bool):
        errors.append(f"schema must be 1, got {raw.get('schema')!r}")
    hooks: list[HookScenario] = []
    skills: list[SkillScenario] = []
    seen: set[tuple[str, str]] = set()
    for kind in ("hook", "skill"):
        entries = raw.get(kind, [])
        if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
            errors.append(f"{kind} must be an array of tables ([[{kind}]])")
            continue
        for index, entry in enumerate(entries):
            where = f"{kind}[{index}]"
            entry_errors = _hook_errors(where, entry) if kind == "hook" else _skill_errors(where, entry)
            errors += entry_errors
            if entry_errors:
                continue
            if (kind, entry["name"]) in seen:
                errors.append(f"{where}: duplicate {kind} scenario name {entry['name']!r}")
                continue
            seen.add((kind, entry["name"]))
            if kind == "hook":
                hooks.append(HookScenario(**entry))
            else:
                skills.append(SkillScenario(
                    name=entry["name"], skills=tuple(entry["skills"]), query=entry["query"],
                    files=tuple(entry.get("files", ())), expected_behavior=tuple(entry["expected_behavior"])))
    if errors:
        raise ScenarioError("; ".join(errors))
    return Scenarios(tuple(hooks), tuple(skills))


def load_scenarios(repo: Path) -> Scenarios:
    path = Path(repo) / SCENARIOS_FILE
    if not path.is_file():
        raise ScenarioError(f"{SCENARIOS_FILE} not found in {repo}")
    try:
        raw = tomllib.loads(path.read_text())
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise ScenarioError(f"{SCENARIOS_FILE}: cannot read: {error}") from error
    try:
        return parse_scenarios(raw)
    except ScenarioError as error:
        raise ScenarioError(f"{SCENARIOS_FILE}: {error}") from error


def canonical_payload(scenario: HookScenario, repo: Path) -> dict:
    payload: dict = {"session_id": "polymorph-scenario", "cwd": os.path.normpath(repo / scenario.cwd),
                     "hook_event_name": NATIVE_EVENT[scenario.event]}
    if scenario.tool is not None:
        payload["tool_name"] = scenario.tool
    tool_input = {key: value for key, value in (("command", scenario.command), ("file_path", scenario.file_path))
                  if value is not None}
    if tool_input or scenario.tool is not None:
        payload["tool_input"] = tool_input
    return payload


def observe(scenario: HookScenario, repo: Path, mapping: dict) -> tuple[str, str]:
    """(outcome, detail): outcome is one of EXPECTATIONS, or "error" when the hook could not
    be judged (missing script, crash, timeout, unreadable output)."""
    from .adapter import AdapterError, capability_env, classify_answer, resolve_script

    try:
        script = resolve_script(repo, scenario.script)
    except AdapterError as error:
        return "error", str(error)
    env = {**os.environ, **capability_env(mapping), "CLAUDE_PROJECT_DIR": str(repo)}
    try:
        proc = subprocess.run([str(script)], input=json.dumps(canonical_payload(scenario, repo)),
                              capture_output=True, text=True, env=env, cwd=repo / scenario.cwd,
                              timeout=HOOK_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as error:
        return "error", f"hook could not run: {error}"
    if proc.returncode == 2:
        return "deny", proc.stderr.strip()
    if proc.returncode != 0:
        return "error", f"hook exited {proc.returncode}: {proc.stderr.strip()}"
    output = proc.stdout.strip()
    if not output:
        return "allow", ""
    try:
        answer = json.loads(output)
    except json.JSONDecodeError:
        return "error", f"hook stdout is not JSON: {output}"
    if not isinstance(answer, dict):
        return "error", f"hook stdout is not a JSON object: {output}"
    kind, values = classify_answer(answer)
    detail = values.get("reason") or values.get("context") or values.get("message") or ""
    return ("allow" if kind == "none" else kind), detail


def run_scenarios(repo: str | Path, harness: str = "claude") -> tuple[list[str], int]:
    """(output lines, exit code): 0 when every hook scenario matched, else 1."""
    from .adapter import AdapterError, load_mapping

    repo = Path(repo).resolve()
    loaded = load_scenarios(repo)
    try:
        mapping = load_mapping(repo, harness)
    except AdapterError as error:
        raise ScenarioError(f"--harness {harness}: {error}") from error
    lines: list[str] = []
    passed = failed = 0
    for scenario in loaded.hooks:
        outcome, detail = observe(scenario, repo, mapping)
        short = " ".join(detail.split())[:REASON_LENGTH]
        if outcome == scenario.expect:
            passed += 1
            lines.append(f"ok    hook  {scenario.name}: {outcome}")
        else:
            failed += 1
            lines.append(f"FAIL  hook  {scenario.name}: want {scenario.expect}, got {outcome}"
                         + (f" ({short})" if short else ""))
    for skill_scenario in loaded.skills:
        lines.append(f"skip  skill {skill_scenario.name}: needs a live harness; not run")
    lines.append(f"{passed} passed, {failed} failed, {len(loaded.skills)} not run")
    return lines, 1 if failed else 0
