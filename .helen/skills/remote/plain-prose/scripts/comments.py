#!/usr/bin/env python3
"""Print the comments and docstrings of code files, so that you can read their prose
without the code around it.

  comments.py [--repo DIR] [--grep REGEX] [PATH ...]

Each line of the output is `path:line: text`. PATH is a file or a directory, from the top
of the repository. Without a PATH, the script reads every file that git tracks. --grep
prints only the lines that match the regular expression, in any letter case.

It reads these files, and ignores all others:

  Python  a name that ends in .py, or a first line that starts with #! and names python.
          Prints each comment, and the docstring of each module, class and function.
  shell   a name that ends in .sh or .bash, or any other first line that starts with #!.
  Nix     a name that ends in .nix.

In shell and Nix files, it prints each line that starts with `#`. It leaves out a comment
that follows code on the same line, and a `/* */` comment in Nix. It also prints a line
that starts with `#` inside a string or a heredoc, because it does not parse these languages.

--repo is any directory in the checkout (default: the current one). It changes nothing.

Exit status: 0; 1 when a file could not be read, or on a refusal; 2 on usage.
Python 3.11+, standard library only.
"""
import argparse
import ast
import io
import os
import re
import subprocess
import sys
import tokenize
import warnings
from pathlib import Path

SUFFIXES = {".py": "python", ".sh": "hash", ".bash": "hash", ".nix": "hash"}


def git(directory, *args):
    result = subprocess.run(["git", "-C", str(directory), *args], capture_output=True,
                            text=True)
    if result.returncode:
        sys.exit(f"refusing: git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout


def kind_of(path):
    """"python", "hash" for a language whose comments start with #, or None."""
    if path.suffix:
        return SUFFIXES.get(path.suffix)
    try:
        with path.open("rb") as handle:
            first = handle.readline(200)
    except OSError:
        return None
    if not first.startswith(b"#!"):
        return None
    return "python" if b"python" in first else "hash"


def python_lines(text):
    """[(line number, text)] of each comment and each line of a docstring."""
    found = [(token.start[0], token.string)
             for token in tokenize.generate_tokens(io.StringIO(text).readline)
             if token.type == tokenize.COMMENT]
    with warnings.catch_warnings():
        # A warning about the file that is read is of no use here.
        warnings.simplefilter("ignore", SyntaxWarning)
        tree = ast.parse(text)
    lines = text.split("\n")
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                                 ast.AsyncFunctionDef)):
            continue
        first = node.body[0] if node.body else None
        if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) \
                and isinstance(first.value.value, str):
            found += [(number, lines[number - 1].strip())
                      for number in range(first.lineno, first.end_lineno + 1)]
    return sorted(found)


def hash_lines(text):
    """[(line number, text)] of each line that starts with #, but not of a #! line."""
    return [(number, line.strip()) for number, line in enumerate(text.split("\n"), 1)
            if line.lstrip().startswith("#")
            and not (number == 1 and line.startswith("#!"))]


def files_at(top, places):
    """The files to read, as paths from the top of the repository."""
    found = []
    for place in places:
        path = top / place
        if not path.exists():
            # An empty output would look like a file without comments.
            sys.exit(f"refusing: {top} has no {place}")
        if not path.resolve().is_relative_to(top):
            sys.exit(f"refusing: {place} is outside {top}")
        if path.is_file():
            found.append(str(path.relative_to(top)))
    folders = [place for place in places if (top / place).is_dir()]
    if folders or not places:
        listed = git(top, "ls-files", "-z", "--", *folders)
        found += [name for name in listed.split("\0") if name]
    return list(dict.fromkeys(found))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="comments.py",
                                     description=__doc__.split("\n\n")[0])
    parser.add_argument("--repo", default=".", help="a directory in the checkout")
    parser.add_argument("--grep", metavar="REGEX", help="print only lines that match")
    parser.add_argument("paths", nargs="*", metavar="PATH",
                        help="a file or directory, from the top of the repository")
    args = parser.parse_args(argv)
    try:
        pattern = re.compile(args.grep or "", re.IGNORECASE)
    except re.error as error:
        parser.error(f"--grep: {error}")
    # A git hook exports these, and they would redirect every git call.
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                 "GIT_COMMON_DIR", "GIT_PREFIX"):
        os.environ.pop(name, None)
    top = Path(git(args.repo, "rev-parse", "--show-toplevel").rstrip("\n")).resolve()
    status = 0
    for name in files_at(top, args.paths):
        kind = kind_of(top / name)
        if kind is None:
            continue
        try:
            text = (top / name).read_text(encoding="utf-8")
            lines = python_lines(text) if kind == "python" else hash_lines(text)
        except (OSError, UnicodeDecodeError, SyntaxError, ValueError,
                tokenize.TokenError) as error:
            print(f"{name}: not read: {error}", file=sys.stderr)
            status = 1
            continue
        for number, line in lines:
            if pattern.search(line):
                print(f"{name}:{number}: {line}")
    return status


if __name__ == "__main__":
    sys.exit(main())
