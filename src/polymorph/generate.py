"""Generate per-harness hook configs from a Canon."""

from __future__ import annotations

import json
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .canon import NON_TOOL_EVENTS, Canon, Hook
from .decisions import Applied, Decision, DecisionError, Mismatch, load_decisions, options_for
from .mapping import Mapping, load_mapping
from .reader_claude import read_claude
from .skill_load import CONFIG_KEY as SKILL_LOG_KEY, check_log_path, recorder_command

ENABLED_FILE = ".polymorph/basecamp/config.toml"
DECISIONS_FILE_FMT = ".polymorph/basecamp/decisions/{}.toml"


@dataclass
class TargetResult:
    harness: str
    path: str
    content: str
    drift: bool = False
    unmapped: list[str] = field(default_factory=list)
    undecided: list[Mismatch] = field(default_factory=list)
    applied: list[Applied] = field(default_factory=list)
    stale: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    native_events: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _read_config(repo: Path) -> dict:
    config_file = repo / ENABLED_FILE
    if not config_file.is_file():
        return {}
    data = tomllib.loads(config_file.read_text())
    bad = set(data) - {"enabled", "fail_open", SKILL_LOG_KEY}
    if bad:
        raise ValueError(f"{config_file}: unknown key(s) {sorted(bad)}")
    return data


def enabled_targets(repo: Path) -> list[str]:
    return list(_read_config(repo).get("enabled", []))


def fail_open_targets(repo: Path) -> list[str]:
    """Harnesses whose generated adapter commands carry --fail-open: a guard fault lets the call run."""
    return list(_read_config(repo).get("fail_open", []))


def skill_log_path(repo: Path) -> str | None:
    """config.toml's skill_log: the repo-relative file skill loads are appended to (issue #135)."""
    config = _read_config(repo)
    if SKILL_LOG_KEY not in config:
        return None
    try:
        return check_log_path(config[SKILL_LOG_KEY])
    except ValueError as error:
        raise ValueError(f"{repo / ENABLED_FILE}: {error}") from error


def adapter_command(harness: str, script: str, timeout: int | float | None = None,
                    fail_open: bool = False) -> str:
    extra = f" --timeout {timeout}" if timeout is not None else ""
    extra += " --fail-open" if fail_open else ""
    # python3, never python: on a python3-only system a bare `python` fails with
    # exit 127 before polymorph runs, and a nonzero non-2 exit does not block
    return (
        f'python3 -m polymorph adapter --harness {harness}{extra} -- '
        f'"$CLAUDE_PROJECT_DIR/{script}"'
    )


def direct_command(script: str) -> str:
    """The hook runs bare: the harness already speaks the canonical protocol."""
    return f'"$CLAUDE_PROJECT_DIR/{script}"'


def hook_command(mapping: Mapping, script: str, timeout: int | float | None = None,
                 fail_open: bool = False) -> str:
    if mapping.delivery == "direct":
        return direct_command(script)
    return adapter_command(mapping.name, script, timeout, fail_open)


def _matcher(hook: Hook, mapping: Mapping) -> tuple[str | None, list[str]]:
    """Native matcher for a hook; second value lists classes with no native tool."""
    if not hook.classes:
        return None, []
    names: list[str] = []
    missing: list[str] = []
    for tool_class in hook.classes:
        if tool_class in mapping.tools:
            names.extend(tool_name for tool_name in mapping.tools[tool_class] if tool_name not in names)
        else:
            missing.append(tool_class)
    return "|".join(names), missing


# Canonical payload fields a hook of each tool class reads (any one of a tuple satisfies it).
# polymorph does not read hook scripts, so this is a model by class, not a scan.
CLASS_FIELDS = {
    "shell": ("shell.command",),
    "edit": ("edit.file_path",),
    "read": ("read.file_path", "read.path", "read.pattern", "read.glob"),
}
BASE_FIELDS = ("tool_name", "cwd", "session_id", "tool_response", "event")


def _provided(mapping: Mapping, tool_class: str) -> bool:
    keys = set(mapping.payload_in)
    if tool_class == "edit" and "extractor" in keys:
        return True
    return bool(keys & set(CLASS_FIELDS[tool_class]))


def hook_mismatches(hook: Hook, mapping: Mapping) -> list[Mismatch]:
    """Everything the target lacks that this hook needs, before any decision.

    The id carries the hook's canonical event: one script registered under several events
    gets one mismatch per event, and one decision answers only its own (issue #37).
    """
    out: list[Mismatch] = []
    base = dict(script=hook.script, event=hook.event, classes=hook.classes)
    if mapping.events.get(hook.event) is None:
        out.append(Mismatch(f"{hook.script}:{hook.event}:no-event", "no-event",
                            detail=f"{mapping.name} has no {hook.event} event",
                            options=options_for("no-event"), **base))
    _, missing = _matcher(hook, mapping)
    if missing:
        out.append(Mismatch(f"{hook.script}:{hook.event}:no-tool-class", "no-tool-class",
                            detail=f"{mapping.name} has no tool for class(es) {', '.join(missing)}",
                            options=options_for("no-tool-class"), **base))
    if mapping.delivery != "direct":  # direct delivery hands the hook the Claude payload unchanged
        lacking = [tool_class for tool_class in hook.classes if tool_class in CLASS_FIELDS and tool_class in mapping.tools and not _provided(mapping, tool_class)]
        lacking_declared = [field for field in hook.reads if field not in mapping.payload_in
                            and not (field == "edit.file_path" and "extractor" in mapping.payload_in)]
        if lacking or lacking_declared:
            parts = []
            if lacking:
                fields = ", ".join(CLASS_FIELDS[tool_class][0] if len(CLASS_FIELDS[tool_class]) == 1 else "read.*" for tool_class in lacking)
                parts.append(f"{fields}, which a {'/'.join(lacking)} hook reads")
            if lacking_declared:
                parts.append(f"{', '.join(lacking_declared)}, which hook-reads.toml says this hook reads")
            out.append(Mismatch(f"{hook.script}:{hook.event}:missing-field", "missing-field",
                                detail=f"{mapping.name} payload_in does not map " + "; ".join(parts),
                                options=options_for("missing-field"), **base))
    return out


@dataclass
class Resolution:
    undecided: list[Mismatch] = field(default_factory=list)
    applied: list[Applied] = field(default_factory=list)
    seen: set[str] = field(default_factory=set)
    notes: list[str] = field(default_factory=list)


def _apply(resolution: Resolution, mismatch: Mismatch, decision: Decision, weakening: bool, text: str) -> None:
    if not any(applied.id == mismatch.id for applied in resolution.applied):
        resolution.applied.append(Applied(mismatch.id, decision.choice, weakening, text))


def _extra_fields_note(canon: Canon, mapping: Mapping) -> list[str]:
    if mapping.delivery == "direct":
        return []
    tool_hooks = [hook for hook in canon.hooks if hook.event not in NON_TOOL_EVENTS]
    classes = {tool_class for hook in tool_hooks for tool_class in (hook.classes or CLASS_FIELDS)}
    used = (set(BASE_FIELDS) | {field for tool_class in classes for field in CLASS_FIELDS.get(tool_class, ())}
            | {field for hook in canon.hooks for field in hook.reads})
    extra = sorted(key for key in mapping.payload_in if key != "extractor" and key not in used)
    if not extra:
        return []
    return [f"{mapping.name}: payload_in maps {', '.join(extra)}, which no hook here reads (not a question)"]


def _add_entry(events: dict[str, list[dict]], native: str, matcher: str | None, entry: dict) -> None:
    groups = events.setdefault(native, [])
    for group in groups:
        if group.get("matcher") == matcher:
            group["hooks"].append(entry)
            return
    groups.append({"matcher": matcher, "hooks": [entry]} if matcher else {"hooks": [entry]})


def _claude_shape(canon: Canon, mapping: Mapping, existing: dict, wrapped: bool,
                  decisions: dict[str, Decision], fail_open: bool = False,
                  skill_log: str | None = None) -> tuple[str, Resolution]:
    """wrapped: ZCode shape (hooks.enabled + hooks.events, per-hook enabled); else Claude Code settings shape."""
    resolution = Resolution()
    resolution.notes += _extra_fields_note(canon, mapping)
    events: dict[str, list[dict]] = {}
    for hook in canon.hooks:
        native = mapping.events.get(hook.event)
        matcher, _ = _matcher(hook, mapping)
        drop = False
        for mismatch in hook_mismatches(hook, mapping):
            resolution.seen.add(mismatch.id)
            decision = decisions.get(mismatch.id)
            if decision is None:
                if not any(existing.id == mismatch.id for existing in resolution.undecided):
                    resolution.undecided.append(mismatch)
                drop = True  # the default is skip; nothing is written while undecided
            elif mismatch.kind == "no-event" and decision.choice.startswith("substitute:"):
                native = decision.choice.split(":", 1)[1]
                canonical_event = next((e for e, n in mapping.events.items() if n == native), None)
                weak = canonical_event != hook.event
                _apply(resolution, mismatch, decision, weak, f"{hook.script} runs on {mapping.name} {native} instead of {hook.event}"
                       + (f" ({canonical_event} is a different event class)" if weak and canonical_event else ""))
            elif mismatch.kind == "missing-field" and decision.choice == "run-empty":
                _apply(resolution, mismatch, decision, True, f"{hook.script} runs without the field {mapping.name} lacks; it sees it empty")
            elif mismatch.kind == "no-tool-class":
                _apply(resolution, mismatch, decision, False, f"{hook.script} not registered for the class(es) {mapping.name} lacks")
                if matcher is not None and not matcher:
                    drop = True
            else:  # skip: no-event or missing-field
                _apply(resolution, mismatch, decision, False, f"{hook.script} not generated for {mapping.name}")
                drop = True
        if drop or native is None:
            continue
        entry: dict = {"type": "command", "command": hook_command(mapping, hook.script, hook.timeout, fail_open)}
        if wrapped:
            entry["enabled"] = True
        if hook.timeout is not None:
            entry["timeout"] = hook.timeout
        _add_entry(events, native, matcher, entry)
    if skill_log is not None and mapping.skill_load is not None:
        entry = {"type": "command", "command": recorder_command(mapping.name, skill_log)}
        if wrapped:
            entry["enabled"] = True
        _add_entry(events, mapping.skill_load["event"], mapping.skill_load.get("matcher"), entry)
    doc = dict(existing)
    doc["hooks"] = {"enabled": True, "events": events} if wrapped else events
    return json.dumps(doc, indent=2) + "\n", resolution


def _claude_like(canon, mapping, existing, decisions, fail_open=False, skill_log=None):
    return _claude_shape(canon, mapping, existing, True, decisions, fail_open, skill_log)


def _claude_settings(canon, mapping, existing, decisions, fail_open=False, skill_log=None):
    return _claude_shape(canon, mapping, existing, False, decisions, fail_open, skill_log)


TEMPLATES = {"claude-like": _claude_like, "claude-settings": _claude_settings}


def generate_target(repo: Path, canon: Canon, mapping: Mapping,
                    decisions: dict[str, Decision] | None = None,
                    fail_open: bool = False) -> TargetResult:
    """decisions None: load the target's decision file; an invalid one raises DecisionError."""
    if mapping.format != "json" or mapping.template not in TEMPLATES:
        raise ValueError(f"{mapping.name}: unsupported format/template {mapping.format}/{mapping.template}")
    native_events = sorted(set(mapping.events.values()))
    if decisions is None:
        decisions, errs = load_decisions(repo, mapping.name, set(native_events))
        if errs:
            raise DecisionError(f"{DECISIONS_FILE_FMT.format(mapping.name)}: " + "; ".join(errs))
    out = repo / mapping.config_path
    # config_path comes from mapping data: refuse a target that leaves the repo
    # through a symlinked component, for the read here and the write in generate()
    real = Path(os.path.realpath(out))
    if not real.is_relative_to(Path(os.path.realpath(repo))):
        raise ValueError(f"{mapping.config_path!r} resolves outside the repository ({real}); "
                         "refusing to read or write it")
    existing: dict = {}
    previous_content = None
    if out.is_file():
        previous_content = out.read_text()
        existing = json.loads(previous_content)
        if not isinstance(existing, dict):
            raise ValueError(f"{out}: existing config is not a JSON object; refusing to overwrite it")
    skill_log = skill_log_path(repo)
    content, resolution = TEMPLATES[mapping.template](canon, mapping, existing, decisions, fail_open, skill_log)
    warnings = []
    if not mapping.verified:
        warnings.append(f"{mapping.name}: mapping has no `verified` field; treat output as unverified")
    if skill_log is not None and mapping.skill_load is not None and mapping.delivery == "direct":
        resolution.notes.append(f"{mapping.name}: the skill-load hook runs `python3 -m polymorph record-skill-load`, so "
                                "polymorph must be importable where this harness runs hooks; the guard hooks "
                                "of this direct target do not need it")
    if skill_log is not None and mapping.skill_load is None:
        warnings.append(f"{mapping.name}: skill loads are not recorded for this harness: its mapping has no "
                        f"[skill_load] table (no skill-load hook is known), so {SKILL_LOG_KEY} gets nothing from it")
    return TargetResult(
        harness=mapping.name, path=mapping.config_path, content=content,
        drift=(previous_content != content) and not resolution.undecided,
        unmapped=list(canon.unmapped), undecided=resolution.undecided, applied=resolution.applied,
        stale=sorted(set(decisions) - resolution.seen), notes=resolution.notes, native_events=native_events,
        warnings=warnings,
    )


def generate(
    repo: str | Path = ".",
    harnesses: list[str] | None = None,
    check: bool = False,
    mappings_dir=None,
    trust_dirs=(),
) -> list[TargetResult]:
    """Compute (and, unless check, write) config for each target."""
    repo = Path(repo).resolve()
    canon = read_claude(repo)
    names = harnesses or enabled_targets(repo)
    fail_open_names = set(fail_open_targets(repo))
    results = []
    for name in names:
        mapping = load_mapping(name, repo, mappings_dir, tuple(trust_dirs))
        target_result = generate_target(repo, canon, mapping, fail_open=name in fail_open_names)
        if not check and target_result.drift:
            dest = repo / target_result.path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(target_result.content)
        results.append(target_result)
    return results
