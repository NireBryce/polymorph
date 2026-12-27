#!/usr/bin/env python3
"""Ask a repository's guard hooks about a shell command, and do not run the command.

  guard_check.py [--repo DIR] [--cwd DIR] [--session ID] -- '<command>'

Claude Code runs the hooks of a repository before each command of its `Bash` tool. In any
other program nothing runs them. This script sends the command to each `PreToolUse` hook
for `Bash` in `.claude/settings.json`, as Claude Code does, and prints the answers.

Give the command as one quoted string. It is data for the hooks, and no shell reads it.
`--repo` is the repository whose hooks are asked; the default is the one that contains the
current folder. `--cwd` is the folder in which the command would run; the default is the
current folder. A hook can keep something for a session, such as a warning that it gives
once. `--session` names the session; by default it is the process that started this one.

The settings are a file of the repository, which can be one that nobody has checked. So a
shell never reads an entry. It has to name one executable script in `.agents/hooks/` or
`.claude/hooks/` of the repository, with nothing after it. Any other entry is refused, and
counts as a hook that could not run.

Exit status, where the first that fits counts:

  2  a hook denies the command, or this script was called with wrong options
  3  a hook wants the user to be asked
  4  the command was not fully checked: a hook could not run, or there is no hook
  0  no hook objects. Reminders can be printed

It does not ask the hooks for other tools, the hooks that run after a command, or hooks in
the user's own settings. The hooks read the text of a command and can miss one.
"""
import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

SETTINGS = ".claude/settings.json"
FOLDERS = (".agents/hooks", ".claude/hooks")
TIMEOUT = 30
STATUS = {"deny": 2, "ask": 3, "error": 4}
VERDICT = {0: "no hook objects", 2: "DENIED: do not run it",
           3: "ASK: put the reason to the user first",
           4: "NOT FULLY CHECKED: tell the user before you run it"}


def is_for_bash(matcher):
    """Whether Claude Code uses a matcher for the tool `Bash`. A matcher is empty, `*`, one
    or more names, or a pattern. A pattern that Python cannot read counts, so that its hook
    is asked and not left out."""
    if matcher in ("", "*", None):
        return True
    if re.fullmatch(r"[\w|, ]+", matcher):
        return "Bash" in re.split(r"\s*[|,]\s*", matcher.strip())
    try:
        return bool(re.search(matcher, "Bash"))
    except re.error:
        return True


def hook_entries(repo):
    """The entries of the `PreToolUse` hooks for `Bash`, in the order of the settings."""
    settings = json.loads((repo / SETTINGS).read_text(encoding="utf-8"))
    return [entry for group in settings.get("hooks", {}).get("PreToolUse", [])
            if is_for_bash(group.get("matcher")) for entry in group.get("hooks", [])]


def script_of(entry, repo):
    """The script that an entry names, or a ValueError that says why it is refused."""
    command = entry.get("command")
    if entry.get("type") != "command" or not isinstance(command, str):
        raise ValueError(f"a hook of the type {entry.get('type')!r} cannot run here")
    words = shlex.split(command)
    if entry.get("args"):
        raise ValueError(f"has arguments, which are not passed on: {entry['args']!r}")
    if len(words) != 1:
        raise ValueError(f"not the path of one script: {command[:80]!r}")
    word = re.sub(r"^\$(CLAUDE_PROJECT_DIR\b|\{CLAUDE_PROJECT_DIR\})",
                  lambda _: str(repo), words[0])
    if "$" in word.removeprefix(str(repo)) or "`" in word:
        raise ValueError(f"needs a shell: {command[:80]!r}")
    path = (repo / word).resolve()
    if not any((repo / folder).resolve() in path.parents for folder in FOLDERS):
        raise ValueError(f"{path} is not in {' or '.join(FOLDERS)}")
    if not (path.is_file() and os.access(path, os.X_OK)):
        raise ValueError(f"{path} is not an executable file")
    return path


def judge(done):
    """(level, text) for a hook that has run: allow, note, ask, deny or error."""
    said = (done.stderr or done.stdout).strip()
    if done.returncode == 2:
        return "deny", said or "exit status 2"
    if done.returncode != 0:
        return "error", f"exit status {done.returncode}: {said[:300]}"
    if not done.stdout.strip():
        return "allow", ""
    try:
        answer = json.loads(done.stdout)
        specific = answer.get("hookSpecificOutput") or {}
        decision = specific.get("permissionDecision")
    except (ValueError, AttributeError):
        return "error", f"an answer that is not a JSON object: {done.stdout.strip()[:200]}"
    text = str(specific.get("permissionDecisionReason") or specific.get("additionalContext")
               or answer.get("reason") or answer.get("stopReason")
               or answer.get("systemMessage") or "").strip()
    if decision in ("deny", "ask"):
        return decision, text
    if answer.get("decision") == "block" or answer.get("continue") is False:
        return "deny", text
    if decision not in (None, "allow"):
        return "error", f"an unknown decision: {decision!r}"
    # A hook without its tools lets the command run, and says that it did not check it.
    if "NOT checked" in text or "NOT run" in text:
        return "error", text
    return ("note", text) if text else ("allow", "")


def ask_hooks(command, repo, cwd, session):
    """[(name of the hook, level, text)]"""
    payload = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                          "tool_input": {"command": command}, "cwd": str(cwd),
                          "session_id": session})
    try:
        entries = hook_entries(repo)
    except (OSError, ValueError, AttributeError, TypeError) as error:
        return [(SETTINGS, "error", f"cannot read it: {error}")]
    if not entries:
        return [(SETTINGS, "error", "it has no PreToolUse hook for Bash")]
    results = []
    for entry in entries:
        name = str(entry.get("command", entry.get("type"))).strip('"').rsplit("/", 1)[-1][:60]
        try:
            script = script_of(entry, repo)
            done = subprocess.run(
                [str(script)], input=payload, text=True, capture_output=True, cwd=cwd,
                env={**os.environ, "CLAUDE_PROJECT_DIR": str(repo)}, timeout=TIMEOUT,
                errors="replace")
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            results.append((name, "error", f"did not run: {error}"))
        else:
            results.append((name, *judge(done)))
    return results


def printable(text, limit=2000):
    """Text that cannot control the terminal. A hook can repeat parts of the command."""
    text = "".join(sign if sign.isprintable() or sign in "\n\t" else "?" for sign in text)
    return text[:limit] + (" [truncated]" if len(text) > limit else "")


def top_of(folder):
    done = subprocess.run(["git", "-C", str(folder), "rev-parse", "--show-toplevel"],
                          capture_output=True, text=True)
    return Path(done.stdout.removesuffix("\n") if done.returncode == 0 else folder).resolve()


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--repo", type=Path, default=Path.cwd(),
                        help="the repository whose hooks are asked")
    parser.add_argument("--cwd", type=Path, default=Path.cwd(),
                        help="the folder in which the command would run")
    parser.add_argument("--session", default=f"guard-check-{os.getppid()}",
                        help="a name for the session, for hooks that remember something")
    parser.add_argument("command", nargs="+", help="the command, as one quoted string")
    options = parser.parse_args()
    command = (options.command[0] if len(options.command) == 1
               else shlex.join(options.command))
    results = ask_hooks(command, top_of(options.repo), options.cwd.resolve(), options.session)
    for name, level, text in results:
        if level != "allow":
            print(f"{level.upper():5} {printable(name)}: {printable(text)}")
    levels = {level for _, level, _ in results}
    status = next((STATUS[level] for level in STATUS if level in levels), 0)
    print(f"guard-check: {VERDICT[status]}")
    return status


if __name__ == "__main__":
    sys.exit(main())
