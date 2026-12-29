#!/usr/bin/env python3
# Written by `helen.py checks sync` from helen, by [checks] in helen's
# config.toml. Change it there: `helen.py check` fails on an edit here.
"""Fail when a doc or a skill names a step of a skill that does not exist.

  step_refs.py [check]

Somebody who changes the steps of a skill does not see who refers to them by number, above
all when the skill comes from another repository. This script reads each Markdown file that
git tracks, and looks for these forms:
  `ship` step 4, `ship`, step 4, step 4 of `ship`, `ship` steps 4 and 5
      a step of the skill in backticks. The name can be bold or a link. Another name in
      backticks, such as a command, does not count.
  step 4
      in `skills/extensions/<name>.md`: a step of the skill <name>, or of the extension.
  `ship` step 4 "push"
      the words in quotes have to be in the text of the step. This also finds a step that has
      its number still and is about something else now.

The steps of a skill are its numbered headings, such as `### 4. Push`. If it has none, they
are the items of its numbered lists that are not indented. Code blocks are not read, and
neither are the copies in `skills/remote/`, because only helen can correct those.

`exclude`, a setting, has starts of paths that are not read. To allow one line, write
`step-refs: allow` in it.

Exit status: 0 when each step exists, 1 when one does not, 2 on wrong use.
"""
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
EXCLUDED = tuple([])
SKILLS = REPO / ".agents/skills"
COPIES = (".helen/skills/remote/", ".agents/.helen/skills/remote/")
EXTENSION = re.compile(r"(?:\.agents/)?\.helen/skills/extensions/([\w-]+)\.md")
ALLOW_MARKER = "step-refs: allow"

# The name can be bold, or the text of a link.
NAME = r"(?:\*\*|\[)?`(?P<skill>[a-z][a-z0-9-]*)`(?:\*\*|\]\([^)\n]*\))?"
# One number, or several: 1 and 2; 1, 2 or 3; 1-3; 1 to 3.
BETWEEN = r"(?:,\s+(?:and\s+|or\s+)?|\s+(?:and|or|to)\s+|[-\u2013])"
STEP = (rf"\b[Ss]teps?\s+(?P<numbers>\d+(?:{BETWEEN}\d+)*)\b"
        r'(?:\s*"(?P<words>[^"\n]+)")?')
WITH_NAME = (re.compile(NAME + r",?\s+" + STEP),
             re.compile(STEP + r"\s+of\s+(?:skill\s+)?" + NAME))
# "Step 8 of the workflow" is not about a skill.
ALONE = re.compile(STEP + r"(?!\s+of\s+(?!(?:the|this)\s+(?:shared\s+)?skill\b))")
HEADING = re.compile(r"#{2,4}\s+(?:Step\s+)?(\d+)(?:[.:)]|\s+[-\u2013\u2014])?\s+(.*)")
ITEM = re.compile(r"(\d+)\.\s+(.*)")
# The rest of the line has no backtick. With one it is inline code, as in ```x```.
FENCE = re.compile(r"\s*(`{3,}(?!.*`)|~{3,})")


def without_code(text):
    """The text with an empty line for each line of a code block, and for an allowed one."""
    fence, lines = "", []
    for line in text.splitlines():
        mark = FENCE.match(line)
        if mark and not fence:
            fence, line = mark[1], ""
        elif mark and mark[1].startswith(fence) and line.strip() == mark[1]:
            fence = line = ""
        lines.append("" if fence or ALLOW_MARKER in line else line)
    return "\n".join(lines)


def steps_of(text):
    """{number: the text of the step, up to the next one}"""
    lines = without_code(text).splitlines()
    for pattern in (HEADING, ITEM):
        steps, number = {}, None
        for line in lines:
            match = pattern.match(line)
            if match:
                number = int(match[1])
                # Two lists can have the same number. A reference can mean either.
                steps[number] = steps.get(number, "") + " " + match[2]
            elif line.startswith("#"):
                number = None
            elif number is not None:
                steps[number] += " " + line
        if steps:
            return steps
    return {}


def references(text, extended=None):
    """(line, skill, number, words) of each reference. `extended` is the skill that a step
    without a name belongs to."""
    text, taken = without_code(text), []
    for pattern in WITH_NAME:
        for match in pattern.finditer(text):
            taken.append(match.span())
            for number in re.findall(r"\d+", match["numbers"]):
                yield (text.count("\n", 0, match.start()) + 1, match["skill"], int(number),
                       match["words"])
    for match in ALONE.finditer(text) if extended else ():
        if not any(start <= match.start() < end for start, end in taken):
            for number in re.findall(r"\d+", match["numbers"]):
                yield (text.count("\n", 0, match.start()) + 1, extended, int(number),
                       match["words"])


def markdown_files():
    listed = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z", "--", "*.md"],
                            capture_output=True, text=True)
    if listed.returncode:
        print(f"git ls-files failed: {listed.stderr.strip()}", file=sys.stderr)
        sys.exit(2)
    for name in filter(None, listed.stdout.split("\0")):
        path = REPO / name
        if not name.startswith(COPIES + EXCLUDED) and path.is_file() \
                and not path.is_symlink():
            yield name, path.read_text(encoding="utf-8", errors="replace")


def problems():
    skills = {path.parent.name: steps_of(path.read_text(encoding="utf-8"))
              for path in SKILLS.glob("*/SKILL.md")}
    for name, text in markdown_files():
        extension = EXTENSION.fullmatch(name)
        extended = extension[1] if extension else None
        for line, skill, number, words in references(text, extended):
            if skill not in skills:
                continue
            steps = skills[skill]
            if skill == extended:       # an extension can have steps of its own
                steps = {**steps_of(text), **steps}
            if number not in steps:
                known = ", ".join(map(str, sorted(steps))) or "none with a number"
                yield f"{name}:{line}: `{skill}` has no step {number}. Its steps: {known}"
            elif words and (missing := [
                    word for word in re.findall(r"\w+", words.lower())
                    if word not in steps[number].lower()]):
                yield (f"{name}:{line}: step {number} of `{skill}` does not have the words "
                       f"{', '.join(missing)}. It starts with: {steps[number].strip()[:60]}")


def main(arguments):
    if arguments not in ([], ["check"]):
        print(__doc__, file=sys.stderr)
        return 2
    found = sorted(set(problems()))
    for problem in found:
        print(problem)
    if found:
        print(f"step_refs: {len(found)} reference(s) to correct. Find the step that is meant "
              "in the SKILL.md, and change the number.")
        return 1
    print("step_refs ok")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
