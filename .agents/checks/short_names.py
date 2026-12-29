#!/usr/bin/env python3
# Written by `helen.py checks sync` from helen, by [checks] in helen's
# config.toml. Change it there: `helen.py check` fails on an edit here.
"""Fail when a Python file gets a new name of one letter.

  short_names.py check            fail when a file has more or fewer than its baseline,
                                  or when it cannot be read
  short_names.py list [<path>...] print each one, with its file and line
  short_names.py update           write the counts of now into the baseline

A name such as `r` says nothing at the place where it is used, and can mean something else
in the next function. Use a name that says what the value is, such as `result` or `repo`.
`_`, for a value that is not used, is allowed.

Variables, parameters, `except ... as` names, the names in the patterns of `match`,
functions, classes and `import ... as` names count. The script reads the syntax tree, so
comments and strings do not.

The baseline is for files from before the check. It has a count for each of them, which can
only become smaller: `check` also fails when a file has fewer names than its count, and
`update` then writes the new one. A file that is not in the baseline has to have none.

It reads the `*.py` files that git tracks, without those whose path starts with an entry of
`exclude`, such as copies of other people's code. To allow a name, write `# short-name: ok`
at the end of its line.

Exit status: 0, 1 when `check` fails, 2 on wrong use.
"""
import ast
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BASELINE = REPO / "scripts/short-names-baseline.json"
EXCLUDED = tuple(["vendor/"])
ALLOWED = {"_"}
PRAGMA = "# short-name: ok"


def tracked_python_files():
    result = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z", "*.py"],
                            capture_output=True, text=True, check=True)
    return [name for name in result.stdout.split("\0")
            if name and not name.startswith(EXCLUDED)]


def is_short(name):
    return name is not None and len(name) == 1 and name not in ALLOWED


def find_sites(source):
    """-> sorted list of (line, name) for each one-character name in `source`.

    Raises SyntaxError when the source does not parse."""
    lines = re.split(r"\r\n|\r|\n", source)   # as the syntax tree counts them
    sites = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Name):
            candidates = [(node.id, node.lineno)]
        elif isinstance(node, ast.arg):
            candidates = [(node.arg, node.lineno)]
        elif isinstance(node, ast.ExceptHandler):
            candidates = [(node.name, node.lineno)]
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            candidates = [(node.name, node.lineno)]
        elif isinstance(node, (ast.MatchAs, ast.MatchStar)):
            candidates = [(node.name, node.lineno)]
        elif isinstance(node, ast.MatchMapping):
            candidates = [(node.rest, node.lineno)]
        elif isinstance(node, ast.alias):
            candidates = [(node.asname, getattr(node, "lineno", 0))]
        else:
            continue
        for name, line in candidates:
            line_text = lines[line - 1] if 0 < line <= len(lines) else ""
            if is_short(name) and PRAGMA not in line_text:
                sites.add((line, name))
    return sorted(sites)


def sites_by_file(files):
    """({file: its sites}, [files that cannot be read]). A file that has no sites is in
    neither. A file that cannot be read is named, and the others are read all the same."""
    found, unread = {}, []
    for name in files:
        try:
            sites = find_sites((REPO / name).read_text())
        except (SyntaxError, UnicodeDecodeError, OSError) as error:
            print(f"short_names: skipped {name}: {error}", file=sys.stderr)
            # A file that is deleted and still in the index has no names.
            if not isinstance(error, FileNotFoundError):
                unread.append(name)
            continue
        if sites:
            found[name] = sites
    return found, unread


def count_by_file(files):
    found, unread = sites_by_file(files)
    return {name: len(sites) for name, sites in found.items()}, unread


def load_baseline():
    if not BASELINE.exists():
        return {}
    return json.loads(BASELINE.read_text())


def write_baseline(counts):
    BASELINE.parent.mkdir(parents=True, exist_ok=True)
    BASELINE.write_text(json.dumps(dict(sorted(counts.items())), indent=2) + "\n")


def cmd_check():
    counts, unread = count_by_file(tracked_python_files())
    baseline = load_baseline()
    problems = [f"{name}: cannot be read, so its names are not checked. Correct it, or add "
                "it to `exclude`." for name in unread]
    for name, count in sorted(counts.items()):
        allowed = baseline.get(name, 0)
        if count > allowed:
            problems.append(
                f"{name}: {count} one-character name(s), baseline allows {allowed}. "
                f"Rename them (`short_names.py list {name}` shows where).")
        elif count < allowed:
            problems.append(
                f"{name}: down to {count} from a baseline of {allowed}. "
                f"Run `short_names.py update` and commit the smaller baseline.")
    for name in sorted(set(baseline) - set(counts) - set(unread)):
        problems.append(
            f"{name}: now clean (or removed) but still in the baseline. "
            f"Run `short_names.py update` and commit the smaller baseline.")
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        return 1
    print(f"short_names ok: {len(counts)} file(s) still baselined, "
          f"{sum(counts.values())} name(s) left to rename")
    return 0


def cmd_list(paths):
    shown = 0
    for name, sites in sites_by_file(paths or tracked_python_files())[0].items():
        for line, variable in sites:
            print(f"{name}:{line}: {variable}")
            shown += 1
    print(f"{shown} site(s)", file=sys.stderr)
    return 0


def cmd_update():
    counts, unread = count_by_file(tracked_python_files())
    # The number of a file that cannot be read is not known, so the old one stays.
    baseline = load_baseline()
    counts |= {name: baseline[name] for name in unread if name in baseline}
    write_baseline(counts)
    print(f"wrote {BASELINE.name}: {len(counts)} file(s)")
    return 0


def main(argv):
    command = argv[0] if argv else "check"
    if command == "check":
        return cmd_check()
    if command == "list":
        return cmd_list(argv[1:])
    if command == "update":
        return cmd_update()
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
