#!/usr/bin/env python3
"""Fails when a kaomoji or a text face is in a repo file, a commit message
or a PR body.

  no_faces.py [check [<path>...]] tracked files (default: every one)
  no_faces.py message <file>      a commit message or PR body file

AGENTS.md ("Kaomoji and emoji go in the transcript only") has agents use
kaomoji in chat and keep them out of anything read without the
conversation. This enforces the face half of that rule. Emoji are not
checked: the repo uses some on purpose (hook warnings, the PR disclosure
line).

What counts as a face:
  kaomoji      a whitespace-separated token of 3 or more characters with at
               least 2 characters from FACE_GLYPHS. Two, so that a lone
               degree sign or middle dot in prose passes.
  ASCII face   a standalone token from ASCII_FACES. Standalone means
               whitespace or the start of the line before it, and
               whitespace, the end of the line or . , ! ? after it, so
               `x: (y)`, URLs and `${var:-default}` do not match.
  shrug        the shrug, which has spaces-free ASCII arms around a face.
Reversed faces, `8` as eyes and `0` as eyes are left out: on 2026-12-07
they matched over 600 lines of code (`];` in bash, `do:`, `0.0`, `80`) and
no face.

A line containing `no-faces: allow` is skipped, for text that has to show
a face (this lint's own docs). This script and its test are skipped whole
(EXEMPT): they are made of faces. In `message` mode, lines starting with
`#` are skipped too, since git strips them from a commit message.

Ported from NireBryce/nixos-configs `flake/scripts/no_faces.py` (2026-12-08);
the dates above are that repo's.

Exit status: 0 nothing found, 1 a face found, 2 usage error.
"""
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
ALLOW_MARKER = "no-faces: allow"
EXEMPT = frozenset({
    REPO / "scripts/no_faces.py",
    REPO / "tests/test_no_faces.py",
})

# Characters kaomoji are built from that prose and code almost never use.
# ASCII punctuation is left out: it is too common to count on its own.
FACE_GLYPHS = frozenset(
    "ツシノﾉヽ乂ლ"        # kana and arms
    "ω∀Дд▽△□ロ益皿"  # mouths
    "°º・･◕◔●•◉ʘ"  # eyes
    "ಠ≧≦＾˘ᴗᵕ✧☆★"  # eyes
    "￣¬╥ಥ"                          # eyes
    "‿﹏︿ε３"                    # mouths
    "╯╰┻┳━┐┌╮╭︵"  # arms, tables
    "｡ﾟ✿♡❤"                    # decoration
    "（）＿＼／；´"        # full-width and accents
)

ASCII_FACES = re.compile(
    r"(?:(?<=\s)|^)("
    r"[:;=][-'^o]?[)(\]\[DPpO03/\\|*]"   # :) :-( ;D =P :/ :3 :|
    r"|\^[_.^o-]?\^"                      # ^_^ ^^ ^.^
    r"|[>xX][_.][<xX]"                    # >_< x_x
    r"|[oO][_.][oO]"                      # o_O O.o
    r"|[-T;][_.][-T;]"                    # -_- T_T ;_;
    r"|<3|XD|xD"
    r")(?=$|[\s.,!?])"
)
SHRUG = re.compile("¯\\\\_\\(.{1,3}\\)_/¯")


def faces_in(line):
    """Every face in one line of text, in the order found."""
    if ALLOW_MARKER in line:
        return []
    found = [match.group(0) for match in SHRUG.finditer(line)]
    for token in line.split():
        glyphs = sum(char in FACE_GLYPHS for char in token)
        if len(token) >= 3 and glyphs >= 2 and token not in found:
            found.append(token)
    found += [match.group(1) for match in ASCII_FACES.finditer(line)]
    return found


def faces_in_text(text, skip_comments=False):
    """[(line number, face)] for a whole text."""
    hits = []
    for number, line in enumerate(text.splitlines(), 1):
        if skip_comments and line.startswith("#"):
            continue
        hits += [(number, face) for face in faces_in(line)]
    return hits


def tracked_files():
    listing = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z"],
                             capture_output=True, text=True, check=True)
    return [REPO / name for name in listing.stdout.split("\0") if name]


def report(label, hits):
    for number, face in hits:
        print(f"{label}:{number}: {face}")


def cmd_check(paths):
    found = 0
    for path in paths or tracked_files():
        path = pathlib.Path(path).resolve()
        if path in EXEMPT:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
            continue  # binary, a submodule, or deleted but still tracked
        hits = faces_in_text(text)
        label = path.relative_to(REPO) if path.is_relative_to(REPO) else path
        report(label, hits)
        found += len(hits)
    return found


def cmd_message(path):
    hits = faces_in_text(pathlib.Path(path).read_text(encoding="utf-8"),
                         skip_comments=True)
    report(path, hits)
    return len(hits)


def main(argv):
    if not argv or argv[0] == "check":
        found = cmd_check(argv[1:])
    elif argv[:1] == ["message"] and len(argv) == 2:
        found = cmd_message(argv[1])
    else:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    if found:
        sys.stdout.flush()  # the list first: the summary below says "above"
        print(f"\nno-faces: {found} kaomoji or text face(s) above. They"
              " belong in the chat transcript only (AGENTS.md, Conventions).",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
