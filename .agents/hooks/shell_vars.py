#!/usr/bin/env python3
# Written by `helen.py hooks sync` from helen, by [hooks] in helen's
# config.toml. Change it there: `helen.py check` fails on an edit here.
"""Resolve the shell variables a command assigns at its start, for git_guard.py.

The git guard reads which repo a command acts on from the command string,
and a path held in a variable (`t=/abs/path` then `git -C $t reset --hard`)
is unknown to it, so it asks. This module rewrites such a command into the
one the shell will run, so the guard can check the real repo:

    set -e
    t=/abs/path
    git -C "$t" checkout -- .      ->   set -e
                                        git -C /abs/path checkout -- .

It resolves only what is certain from the text alone:

- The assignments form a prefix of the command: each is its own statement,
  `name=value` followed by `;`, `&&` or a newline, and only `set` option
  lines may come before or between them. An assignment of a literal always
  succeeds, so nothing before it can skip it.
- The name is lowercase (`[a-z_][a-z0-9_]*`). Environment variables that
  change what git or the shell does (`GIT_DIR`, `PATH`, `CDPATH`) are
  uppercase, and assigning one of those can change an exported value.
- The value is a plain word: the characters the guard's own whitelist
  accepts, an optional leading `~` or `~/`, and `$name` or `${name}` for a
  name the prefix already resolved. No quotes, globs, `$(...)` or spaces.
- Nothing after the prefix can rebind a name it assigned: a later `name=`,
  `name+=` or `name[0]=`, `for name`, `select name`, `read`, `unset`, `export`, `local`, `declare`, `typeset` or
  `readonly` naming it, or `${name` followed by an operator, leaves the
  whole command unresolved. So does `printf`, `mapfile`, `readarray`,
  `getopts`, `let`, `wait` or `coproc` naming it.
- The command has no heredoc, backtick, `((`, `eval`, `source` or `.`
  (a `.` word on its own) after the prefix. Those run text that the
  substitution would misread, so nothing is resolved.

The rest of the command is copied as written, with `$name`, `${name}`,
`"$name"` and `"${name}"` replaced by the value outside single quotes and
backslash escapes. The assignment lines are dropped from the output: they
move no repo, and the guard's whitelist does not model them.

When nothing can be resolved, the command is printed unchanged, so the
guard falls back to asking.

Usage: shell_vars.py < command   prints the resolved command on stdout.
"""
import os
import re
import sys

NAME = r"[a-z_][a-z0-9_]*"
PLAIN_CHARS = r"[A-Za-z0-9_./:@=+,^%-]"
SEPARATOR = re.compile(r"[ \t]*(?:;|&&|\n)[ \t\n]*")
ASSIGNMENT = re.compile(rf"(?P<name>{NAME})=(?P<value>(?:{PLAIN_CHARS}|~|\$\{{?{NAME}\}}?)+)")
SET_LINE = re.compile(r"set(?:[ \t]+(?:[-+][a-zA-Z]*o[ \t]+[a-z]+|[-+][a-zA-Z]+))+")
REFERENCE = re.compile(rf"\$(?:\{{(?P<braced>{NAME})\}}|(?P<bare>{NAME}))")
UNSAFE_REST = re.compile(
    r"<<|`|\(\(|(?<![\w-])(?:eval|source)(?![\w-])|(?<![^\s;&|(){}])\.(?=[ \t])")
REBINDING_WORDS = ("for", "select", "read", "unset", "export", "local", "declare",
                   "typeset", "readonly", "printf", "mapfile", "readarray",
                   "getopts", "let", "wait", "coproc")


def expand_value(raw, known):
    """The value an assignment's word gives, or None when it is not certain:
    a reference to a name the prefix has not resolved, or a `~` anywhere but
    the start."""
    if "~" in raw[1:]:
        return None
    value = raw
    if value == "~" or value.startswith("~/"):
        value = os.path.expanduser("~") + value[1:]
    unresolved = []

    def replace(match):
        name = match.group("braced") or match.group("bare")
        if name not in known:
            unresolved.append(name)
            return match.group(0)
        return known[name]

    value = REFERENCE.sub(replace, value)
    if unresolved or "$" in value:
        return None
    return value


def split_prefix(command):
    """(the `set` lines kept, {name: value}, the rest of the command)."""
    known = {}
    kept = []
    position = 0
    while True:
        set_match = SET_LINE.match(command, position)
        assign_match = ASSIGNMENT.match(command, position)
        match = set_match or assign_match
        if match is None:
            break
        separator = SEPARATOR.match(command, match.end())
        if separator is None:
            break
        if match is assign_match:
            value = expand_value(match.group("value"), known)
            if value is None:
                break
            known[match.group("name")] = value
        else:
            kept.append(match.group(0))
        position = separator.end()
    return kept, known, command[position:]


def rebound(name, rest):
    """True when `rest` may give `name` another value."""
    if re.search(rf"(?<![\w$]){name}(?:\[[^\]]*\])?\+?=", rest):
        return True
    if re.search(rf"\$\{{{name}[^}}]", rest):
        return True
    words = "|".join(REBINDING_WORDS)
    return bool(re.search(rf"(?<![\w-])(?:{words})\b[^;&|\n]*(?<![\w$]){name}\b",
                          rest))


def substitute(rest, known):
    """`rest` with each reference to a known name replaced by its value,
    outside single quotes and escapes."""
    out = []
    index = 0
    in_double = False
    while index < len(rest):
        char = rest[index]
        if char == "\\" and index + 1 < len(rest):
            out.append(rest[index:index + 2])
            index += 2
            continue
        if char == "'" and not in_double:
            end = rest.find("'", index + 1)
            end = len(rest) if end == -1 else end + 1
            out.append(rest[index:end])
            index = end
            continue
        if char == '"':
            # `"$name"` alone in its quotes: the plain value, unquoted.
            whole = re.compile(rf'"\$(?:\{{({NAME})\}}|({NAME}))"')
            match = whole.match(rest, index) if not in_double else None
            if match and (match.group(1) or match.group(2)) in known:
                out.append(known[match.group(1) or match.group(2)])
                index = match.end()
                continue
            in_double = not in_double
            out.append(char)
            index += 1
            continue
        if char == "$":
            match = REFERENCE.match(rest, index)
            if match and (match.group("braced") or match.group("bare")) in known:
                out.append(known[match.group("braced") or match.group("bare")])
                index = match.end()
                continue
        out.append(char)
        index += 1
    return "".join(out)


def resolve(command):
    """The command with its leading assignments applied, or the command
    unchanged when none can be."""
    kept, known, rest = split_prefix(command)
    if not known or UNSAFE_REST.search(rest):
        return command
    if any(rebound(name, rest) for name in known):
        return command
    return "\n".join([*kept, substitute(rest, known)])


if __name__ == "__main__":
    sys.stdout.write(resolve(sys.stdin.read()))
