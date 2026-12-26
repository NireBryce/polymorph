#!/usr/bin/env python3
# Written by `helen.py checks sync` from helen, by [checks] in helen's
# config.toml. Change it there: `helen.py check` fails on an edit here.
"""Fail when a kaomoji or a text face is in a file, a commit message or the text of a pull
request.

  no_faces.py [check [<path>...]]   the files that git tracks (default: every one)
  no_faces.py message <file>        a commit message, or the text of a pull request

An agent can use a face in a chat. In a file or a commit, a reader does not have the
conversation, and the face says nothing. Emoji are not checked.

What counts as a face:
  kaomoji      a word of 3 or more characters, 2 or more of them from FACE_GLYPHS. With one,
               a degree sign or a middle dot in prose would count.
  text face    a word from ASCII_FACES. A space or the start of the line is before it, and a
               space, the end of the line or one of . , ! ? is after it, so that `x: (y)`,
               a URL and `${var:-default}` do not count.
  shrug        the one with arms of ASCII signs around a face.
Faces that look to the left, and `8` or `0` as eyes, do not count, because code has too many
words of that shape, such as `];`, `do:` and `0.0`.

A line with `no-faces: allow` is not read. This script is not read either. In a commit
message, lines that start with `#` are not read, because git removes them.

Exit status: 0 when there is no face, 1 when there is one, 2 on wrong use.
"""
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
ALLOW_MARKER = "no-faces: allow"
ITSELF = pathlib.Path(__file__).resolve()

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
    for number, line in enumerate(text.split("\n"), 1):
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
        if path == ITSELF:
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
              " belong in a chat only.",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
