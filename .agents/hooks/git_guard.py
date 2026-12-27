#!/usr/bin/env python3
# Written by `helen.py hooks sync` from helen, by [hooks] in helen's
# config.toml. Change it there: `helen.py check` fails on an edit here.
"""Decide about one shell command, for git-guard-pretooluse.sh, whose header says what the
hook does and for whom.

  git_guard.py < input of a PreToolUse hook     prints the answer of the hook, or nothing

It reads the command as the shell does: quotes, escapes, comments, heredocs, separators
(`read_commands`). It does not run any part of it. Then it goes through three steps:

1. SORT each command (`sort_commands`):
   - git, with words that are certain, is checked word by word;
   - a command that only prints or searches, such as `grep` or `echo`, is data. What it
     says about git is no git command. When the same command line also has something that
     could run it, such as `| bash`, it is read as code after all;
   - every other command can do anything, such as `bash -c "..."`, `xargs` or a script. Its
     text is searched for git commands (`read_text`), and never counts as certain.

2. FOLLOW the git commands in their order (`Walk`), with the folder of each. For one that
   discards something, `git status` says whether there is something to lose:
   - there is: a deny, with the paths. An ask has no effect under `--permission-mode auto`,
     and a deny reaches the agent in every mode;
   - there is not, and every command is one that this script understands: no answer;
   - it cannot be sure: an ask. This is so for a folder in a variable, a subshell, a loop,
     a pipe, a redirect, or an unknown program beside the git command.
   The status is from before the command (§22 in helen's lessons). So the files of a stash
   that the same command restores first count as changes too, and a `reset` after a
   `switch` is about the commits of the other branch.

3. ASK about what no status can settle (`ASKS`), such as a forced push.

A deny wins over an ask. `stash push` is in neither list, because it moves work and does not
drop it, and neither is `checkout <word>` when the word is a commit: git carries local
changes over, or refuses.

It has to run with an old Python too, such as 3.9 of macOS: a guard that does not start
checks nothing.
"""
import json
import os
import re
import subprocess
import sys
import time

TRUNKS = "main experimental".split()
# Claude Code stops the hook after the seconds in its settings, and then runs the command
# without a check. So ask before that (§23 in helen's lessons).
TIME_LIMIT = 20
SHOWN = 20
# git acts on the repository that these name, and not on the one of the folder.
REPOSITORY_VARIABLES = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")


class Unsure(Exception):
    """Why the guard cannot say what a command would do."""


# ---- reading a command as the shell does --------------------------------

class Word:
    """A word as the program gets it. `sure` is false when only the shell knows it, as for
    a variable or a glob."""

    def __init__(self, text, sure=True):
        self.text, self.sure = text, sure


class Command:
    """One command of a line, with what is around it."""

    def __init__(self):
        self.words = []
        self.raw = ""           # its text, with the quotes and without a heredoc
        self.data = []          # what it reads: the text of heredocs and `<<<`
        self.code = []          # what the shell runs for it: `$(...)`, `<(...)`
        self.redirected = False
        self.alone = True       # false in a pipe, a group, a loop or the background


OPERATOR = re.compile(r"&&|\|\||;;&?|;&|\|&|[;|()\n]|&(?!>)")
# A number or `{name}` in front of the sign is the file that it is about.
REDIRECT = re.compile(r"&>>?|(?:\d+|\{[A-Za-z_]\w*\})?(?:<<<|<<-?|<>|<&|>>|>\||>&|<(?!\()|>(?!\())")
# Words that come before a command, or around several.
RESERVED = {"{", "}", "!", "if", "then", "elif", "else", "fi", "while", "until", "do", "done"}
BRACES = re.compile(r"\{[^{}]*(?:,|\.\.)[^{}]*\}")
ASSIGNMENT = re.compile(r"[A-Za-z_]\w*(?:\[[^\]]*\])?\+?=")


def heredoc(text, position, end, tabs):
    """(the lines of a heredoc as one text, the place after the line that ends it)."""
    lines = []
    while position < len(text):
        stop = text.find("\n", position)
        stop = len(text) if stop < 0 else stop
        line = text[position:stop]
        line, position = line.lstrip("\t") if tabs else line, stop + 1
        if line == end:
            return "\n".join(lines), min(position, len(text))
        lines.append(line)
    raise Unsure("cannot find where a heredoc ends")


QUOTED_TEXT = re.compile(
    r"\$\(\s*cat\s+<<(-?)[ \t]*(?:'(\w+)'|\"(\w+)\"|\\(\w+))[ \t]*\n")


def quoted_text(text, position):
    """(the text, the place after it) of a `$(cat <<'EOF' ... EOF )`, or None when it is
    something else. In double quotes it is only its text, as in the message of a commit."""
    opener = QUOTED_TEXT.match(text, position)
    if not opener:
        return None
    body, position = heredoc(text, opener.end(), opener[2] or opener[3] or opener[4],
                             opener[1])
    closed = re.compile(r"\s*\)").match(text, position)
    return (body.rstrip("\n"), closed.end()) if closed else None


def after_single_quote(text, position):
    """The place after the quote that ends what is open at `position`. In `$'...'` a
    backslash protects a quote."""
    escapes = text[max(0, position - 2):position] == "$'"
    while position < len(text):
        if text[position] == "'":
            return position + 1
        position += 2 if escapes and text[position] == "\\" else 1
    raise Unsure("cannot find where a quote ends")


def closing(text, position, closer):
    """The place after the `)` or `}` that closes what is open at `position`."""
    opener = {")": "(", "}": "{"}[closer]
    depth = 1
    while position < len(text):
        sign = text[position]
        if sign == "\\":
            position += 1
        elif sign == "'":
            position = after_single_quote(text, position + 1) - 1
        elif sign == '"':
            position = after_double_quote(text, position + 1) - 1
        elif sign == opener:
            depth += 1
        elif sign == closer:
            depth -= 1
            if not depth:
                return position + 1
        position += 1
    raise Unsure("cannot find where a part of it ends")


def after_double_quote(text, position):
    while position < len(text):
        if text[position] == "\\":
            position += 1
        elif text[position] == '"':
            return position + 1
        elif text.startswith("$(", position):
            position = closing(text, position + 2, ")") - 1
        position += 1
    raise Unsure("cannot find where a quote ends")


class Reader:
    """Splits a text into commands. It raises Unsure when the text has no end where the
    shell would look for one."""

    def __init__(self, text):
        self.text, self.position = text, 0
        self.commands, self.command, self.start = [], Command(), 0
        self.heredocs = []      # (command, the word that ends it, tabs allowed, quoted)
        self.grouped = False    # a `(`, a loop or a condition is somewhere in the text

    def read(self):
        text = self.text
        while self.position < len(text):
            operator = OPERATOR.match(text, self.position)
            redirect = REDIRECT.match(text, self.position)
            if text.startswith("\\\n", self.position):
                self.position += 2
            elif text[self.position] in " \t\r":
                self.position += 1
            elif text[self.position] == "#":
                end = text.find("\n", self.position)
                self.finish("")
                self.position = self.start = len(text) if end < 0 else end
            elif redirect:
                self.redirect(redirect[0])
            elif operator:
                self.finish(operator[0])
                self.position = self.start = operator.end()
                if operator[0] == "\n":
                    self.read_heredocs()
            else:
                self.add(self.word())
        self.finish("")
        if self.heredocs:
            raise Unsure("cannot find where a heredoc ends")
        for command in self.commands:
            command.alone = command.alone and not self.grouped
        return self.commands

    def finish(self, operator):
        """End the command that is being read, at an operator."""
        command = self.command
        command.raw = self.text[self.start:self.position].strip()
        if operator in ("(", ")", ";;", ";&", ";;&"):
            self.grouped = True
        joined = operator in ("|", "|&", "||", "&")
        if command.words or command.redirected:
            command.alone = command.alone and not joined
            self.commands.append(command)
        self.command = Command()
        self.command.alone = not joined

    def add(self, word):
        words = self.command.words
        if not words and word.sure and word.text in RESERVED:
            self.grouped = True
            self.start = self.position
            return
        words.append(word)

    def redirect(self, sign):
        command = self.command
        command.redirected = True
        self.position += len(sign)
        while self.text[self.position:self.position + 1] in (" ", "\t"):
            self.position += 1
        start = self.position
        target = self.word()
        sign = re.sub(r"^(?:\d+|\{\w+\})", "", sign)
        if sign == "<<<":
            command.data.append(target.text)
        elif sign in ("<<", "<<-"):
            quoted = bool(re.search(r"[\\'\"]", self.text[start:self.position]))
            self.heredocs.append((command, target.text, sign == "<<-", quoted))

    def read_heredocs(self):
        for command, end, tabs, quoted in self.heredocs:
            body, self.position = heredoc(self.text, self.position, end, tabs)
            command.data.append(body)
            # With a plain word at its start, the shell runs what is in `$(...)`.
            if not quoted and re.search(r"\$\(|`", body):
                command.code.append(body)
        self.heredocs, self.start = [], self.position

    def word(self):
        """The next word."""
        text, start = self.text, self.position
        found, bare, sure = [], [], True        # `bare` is what no quote protects
        while self.position < len(text):
            sign = text[self.position]
            if text.startswith(("<(", ">("), self.position):
                self.position += 1
                self.substitution()
                sure = False
            elif sign in " \t\r\n;&|()<>":
                break
            elif sign == "\\":
                if text.startswith("\\\n", self.position):
                    self.position += 2
                    continue
                found.append(text[self.position + 1:self.position + 2])
                bare.append("_")
                self.position += 2
            elif sign == "'":
                end = after_single_quote(text, self.position + 1)
                found.append(text[self.position + 1:end - 1])
                bare.append("_")
                self.position = end
            elif sign == '"':
                part, certain = self.double_quoted()
                found.append(part)
                bare.append("_")
                sure = sure and certain
            elif sign in "$`":
                part, certain = self.expansion()
                found.append(part)
                bare.append("_")
                sure = sure and certain
            else:
                found.append(sign)
                bare.append(sign)
                self.position += 1
        if self.position == start:
            # A redirect without a target, or a `)` where a word has to be.
            raise Unsure("cannot read it as a shell command")
        value, unquoted = "".join(found), "".join(bare)
        if unquoted == "~" or unquoted.startswith("~/"):
            value = os.path.expanduser("~") + value[1:]
        elif unquoted.startswith("~"):
            sure = False
        if BRACES.search(unquoted) or (re.search(r"[*?\[]", unquoted) and unquoted != "["):
            sure = False
        return Word(value, sure)

    def double_quoted(self):
        """(the text, whether it is certain) of a part in double quotes."""
        text, found, sure = self.text, [], True
        self.position += 1
        while self.position < len(text):
            sign = text[self.position]
            message = quoted_text(text, self.position) if sign == "$" else None
            if sign == '"':
                self.position += 1
                return "".join(found), sure
            if sign == "\\" and text[self.position + 1:self.position + 2] in tuple('"\\$`\n'):
                following = text[self.position + 1]
                found.append("" if following == "\n" else following)
                self.position += 2
            elif message:
                part, self.position = message
                found.append(part)
            elif sign in "$`":
                part, certain = self.expansion()
                found.append(part)
                sure = sure and certain
            else:
                found.append(sign)
                self.position += 1
        raise Unsure("cannot find where a quote ends")

    def expansion(self):
        """(the text as it is written, whether it stands for itself) of a `$` or a backtick."""
        text, start = self.text, self.position
        if text[start] == "`":
            end = start + 1
            while text[end:end + 1] not in ("`", ""):
                end += 2 if text[end] == "\\" else 1
            if end >= len(text):
                raise Unsure("cannot find where a part of it ends")
            self.command.code.append(text[start + 1:end])
            self.position = end + 1
        elif text.startswith("$(", start):
            self.position += 1
            self.substitution()
        elif text.startswith("${", start):
            self.position = closing(text, start + 2, "}")
            self.command.code.append(text[start + 2:self.position - 1])
        else:
            name = re.compile(r"\$(?:\w+|[@*#?$!-]|(?=['\"]))").match(text, start)
            self.position = name.end() if name else start + 1
            return text[start:self.position], not name
        return text[start:self.position], False

    def substitution(self):
        """Skip a `(...)`, and keep what is in it as code."""
        end = closing(self.text, self.position + 1, ")")
        self.command.code.append(self.text[self.position + 1:end - 1])
        self.position = end


def read_commands(text):
    return Reader(text).read()


# ---- git commands --------------------------------------------------------

class Git:
    """One git command: the folder of `-C` or None, the other options before the
    subcommand, the subcommand, and its words."""

    def __init__(self, words, sure=True):
        self.folder, self.options, self.sure = None, [], sure
        position = 0
        while position < len(words) and words[position].text.startswith("-"):
            option = words[position]
            position += 1
            if option.text in ("-C", "-c", "--git-dir", "--work-tree", "--namespace",
                               "--exec-path", "--super-prefix", "--config-env"):
                value = words[position] if position < len(words) else Word("", False)
                position += 1
                if option.text == "-C" and self.folder is None and not self.options:
                    self.folder = value
                    continue
                self.options.append(value)
            self.options.append(option)
        self.name = words[position].text if position < len(words) else ""
        self.words = words[position + 1:]
        self.args = [word.text for word in self.words]
        self.shown = " ".join(["git", *(word.text for word in words)])

    def plain(self):
        """Whether each word is certain, and there is no option but one `-C`."""
        return self.sure and not self.options and all(
            word.sure for word in [*self.words, self.folder or Word("")]) \
            and bool(re.fullmatch(r"[a-z][a-z-]*", self.name))

    def flags(self):
        """The options of the subcommand, which end at `--`."""
        end = self.args.index("--") if "--" in self.args else len(self.args)
        return [arg for arg in self.args[:end] if arg.startswith("-") and arg != "-"]

    def has(self, letters="", *names):
        """Whether one of the options is there: a letter, alone or in a group such as
        `-fd`, or a name. git takes the start of a long name too."""
        for flag in self.flags():
            if flag.startswith("--"):
                given = flag.split("=")[0]
                if any(name == given or name.startswith(given) for name in names):
                    return True
            elif any(letter in flag[1:] for letter in letters):
                return True
        return False


def is_forced(git):
    """-f or --force. --force-with-lease and --force-if-includes are other options: they
    refuse to overwrite what this clone has not seen."""
    # What follows `b` in a group is the name of the new branch.
    return any(flag == "--force" or (
        "--force".startswith(flag) and len(flag) > 2 and git.name != "push")
        or (not flag.startswith("--") and "f" in re.split("[bBcC]", flag[1:])[0])
        for flag in git.flags())


def operands(git, with_value=()):
    """(the words before `--`, those after it, whether a `--` is there) without options and
    without the values of the options in `with_value`."""
    before, position = [], 0
    while position < len(git.words):
        word = git.words[position]
        position += 1
        if word.text == "--":
            return before, git.words[position:], True
        if word.text in with_value:
            position += 1
        elif not word.text.startswith("-") or word.text == "-":
            before.append(word)
    return before, [], False


def one_operand(git):
    """The one word that is not an option, or "". When there are more, or it comes after a
    `--`, they are paths."""
    before, after, _ = operands(git)
    return before[0].text if len(before) == 1 and not after else ""


# ---- which work a git command discards ----------------------------------

class Discard:
    """What a git command would overwrite or delete. `lost` says which lines of the status
    count: "tracked", "untracked", "ignored" (with the untracked ones), "only ignored", or
    "any" for whatever is at the paths. `paths` are the words that name them, or None for
    the whole tree."""

    def __init__(self, lost, paths=None, source=None, side=False, lone=False):
        self.lost, self.paths, self.source = lost, paths, source
        self.side = side        # it takes one side of a conflict
        self.lone = lone        # one word, which is a branch when it is a commit


def discard_of(git, folder):
    """The Discard of a git command, or None. `folder` is where it runs, or None."""
    find = {"reset": of_reset, "checkout": of_checkout, "switch": of_switch,
            "checkout-index": of_switch, "clean": of_clean, "restore": of_restore,
            "rm": of_rm, "mv": of_mv}.get(git.name)
    return find(git, folder) if find else None


def of_reset(git, _folder):
    # `--h` is `--hard` or `--help`, and git takes neither.
    hard = any("--hard".startswith(flag) and len(flag) > 3 for flag in git.flags())
    return Discard("tracked") if hard else None


def of_switch(git, _folder):
    return Discard("tracked") if is_forced(git) or git.has("", "--discard-changes") else None


def of_checkout(git, _folder):
    if is_forced(git):
        return Discard("tracked")
    if git.has("bB", "--orphan"):
        return None             # a start point, and no paths
    before, after, dashes = operands(git, ("--pathspec-from-file",))
    side = "--ours" in git.args or "--theirs" in git.args
    if any(flag.startswith("--pathspec-from-file") for flag in git.flags()):
        return Discard("tracked", source=before[0] if before else None)
    if dashes and not after and not git.sure:
        return Discard("tracked")       # another program adds the paths, such as xargs
    if (dashes and after) or len(before) > 1:
        return Discard("tracked", [*before[1:], *after], before[0] if before else None, side)
    if side or git.has("p", "--patch") or any(
            flag.startswith("--conflict=") for flag in git.flags()):
        return Discard("tracked", before, side=side)
    return Discard("tracked", before, lone=True) if before and not dashes else None


def of_restore(git, _folder):
    """It writes files unless --staged is given without --worktree."""
    source, paths, staged, worktree, whole = None, [], False, False, False
    words = iter(git.words)
    for word in words:
        text = word.text
        if text == "--":
            paths += words
        elif text in ("--source", "--pathspec-from-file"):
            value = next(words, None)
            source, whole = (value, whole) if text == "--source" else (source, True)
        elif text.startswith("--source="):
            source = Word(text.split("=", 1)[1], word.sure)
        elif text.startswith("--"):
            staged, worktree = staged or text == "--staged", worktree or text == "--worktree"
            whole = whole or text.startswith("--pathspec-from-file=")
        elif text.startswith("-") and len(text) > 1:
            # What follows `s` in a group is the source.
            letters, has_source, value = text[1:].partition("s")
            staged, worktree = staged or "S" in letters, worktree or "W" in letters
            if has_source:
                source = Word(value, word.sure) if value else next(words, None)
        else:
            paths.append(word)
    if staged and not worktree:
        return None
    side = "--ours" in git.args or "--theirs" in git.args
    return Discard("tracked", None if whole else paths, source, side)


def of_rm(git, _folder):
    if not is_forced(git) or git.has("n") or "--cached" in git.args \
            or "--dry-run" in git.args:
        return None
    before, after, _ = operands(git, ("--pathspec-from-file",))
    whole = any(flag.startswith("--pathspec-from-file") for flag in git.flags())
    return Discard("tracked", None if whole else before + after)


def of_clean(git, _folder):
    allowed = any(option.text.lower() == "clean.requireforce=false" for option in git.options)
    if not (is_forced(git) or allowed) or git.has("n") or "--dry-run" in git.args:
        return None
    lost = "ignored" if git.has("x") else "only ignored" if git.has("X") else "untracked"
    before, after, _ = operands(git)
    # What the pattern of -e keeps is not known here.
    return Discard(lost, None if git.has("e", "--exclude") else before + after)


def of_mv(git, folder):
    """With -f it replaces what is where the files go. What moves keeps its changes."""
    if not is_forced(git) or git.has("n") or "--dry-run" in git.args:
        return None
    before, after, _ = operands(git)
    *sources, target = before + after or [Word("")]
    if not sources:
        return None
    place = target.text.rstrip("/")
    if len(sources) > 1 or os.path.isdir(os.path.join(folder or "", place)):
        return Discard("any", [
            Word(place + "/" + os.path.basename(source.text.rstrip("/")),
                 source.sure and target.sure) for source in sources])
    return Discard("any", [Word(place, target.sure)])


def moved_branch(git):
    """The Word for the branch that a command would put on another commit, or None:
    `checkout -B`, `switch -C`, `branch -f`, `branch -M|-C`, `update-ref refs/heads/...`."""
    if git.name in ("checkout", "switch"):
        letter = "B" if git.name == "checkout" else "C"
        for word, following in zip(git.words, git.words[1:]):
            if re.fullmatch(f"-[a-zA-Z]*{letter}", word.text) \
                    or (git.name == "switch" and word.text == "--force-create"):
                return following
    elif git.name == "update-ref" and not git.has("d", "--delete", "--stdin"):
        for word in git.words:
            if word.text.startswith("refs/heads/"):
                return Word(word.text[len("refs/heads/"):], word.sure)
    elif git.name == "branch" and not git.has("dD", "--delete"):
        names, _, _ = operands(git, (
            "-u", "--set-upstream-to", "--contains", "--no-contains", "--merged",
            "--no-merged", "--points-at", "--sort", "--format"))
        moves = git.has("mMcC", "--move", "--copy")
        if names and (is_forced(git) or "f" in "".join(
                flag for flag in git.flags() if not flag.startswith("--"))
                or git.has("MC")):
            return names[-1 if moves else 0]
    return None


# ---- what to ask about ---------------------------------------------------

def deletes_on_remote(git):
    return git.name == "push" and (git.has("d", "--delete") or any(
        re.match(r"\+?:[A-Za-z]", arg) for arg in git.args))


# (whether a git command is one, the same for a text that is no certain git command, the
# reason). A pattern is for git through a variable or in the text of another program, and
# a list of patterns has to match as a whole. The first that fits is the answer.
FORCE = r"(?:^|\s)(?:-[a-zA-Z]*f[a-zA-Z]*|--force)(?=\s|$)"
ASKS = (
    (lambda git: git.name == "read-tree" and git.has("u", "--update"),
     [r"\bgit\b.*\sread-tree\s(?:.*\s)?(?:-[a-zA-Z]*u[a-zA-Z]*|--update)(?=\s|$)"],
     "'git read-tree -u' writes the tree it reads into the working tree, overwriting "
     "uncommitted changes to the paths it updates. Confirm nothing uncommitted is about to "
     "be lost."),
    (lambda git: git.name == "push" and (
        is_forced(git) or any(arg.startswith("+") and len(arg) > 1 for arg in git.args)),
     [r"\bpush\b", FORCE + r"|\bpush\b.*\s['\"]?\+\S"],
     "This looks like a force push (--force, -f or a + before the refspec, not "
     "--force-with-lease) -- it can overwrite remote history and silently discard someone "
     "else's commits. Confirm this is intended, or use --force-with-lease so it fails "
     "instead of overwriting unseen work."),
    (lambda git: git.name == "push" and "--prune" in git.args,
     [r"\bpush\b.*\s--prune(?=\s|$)"],
     "'git push --prune' deletes every remote branch that has no local branch of the same "
     "name, also those of other people. Confirm that is really intended."),
    (lambda git: (git.name == "reflog" and git.args[:1] in (["expire"], ["delete"]))
     or (git.name == "gc" and any(arg.startswith("--prune=") for arg in git.args))
     or (git.name == "update-ref" and git.has("d", "--delete")),
     [r"\breflog\s+(?:expire|delete)\b|\bgc\b.*\s--prune=|\bupdate-ref\b.*\s(?:-d|--delete)\b"],
     "This deletes a ref, or the entries of the reflog or the objects that a lost commit "
     "could be brought back from. Confirm that nothing in them is needed."),
    (deletes_on_remote,
     [r"\bpush\b", r"--delete\b|(?:^|\s)-d(?=\s|$)|\s['\"]?:[A-Za-z]"],
     "This looks like it deletes a remote branch or tag. Confirm the ref is actually meant "
     "to go -- this is the routine post-merge cleanup step in the ship skill, but is "
     "otherwise hard to undo once someone else has fetched it."),
    (lambda git: git.name == "branch" and (
        git.has("D") or (git.has("d", "--delete") and git.has("f", "--force"))),
     [r"\bbranch\b", r"(?:^|\s)-[a-zA-Z]*D[a-zA-Z]*(?=\s|$)|"
                     r"\bbranch\b.*\s(?:-d|--delete)\b.*\s(?:-f|--force)\b|"
                     r"\bbranch\b.*\s(?:-f|--force)\b.*\s(?:-d|--delete)\b|\s-(?:df|fd)\b"],
     "'-D' force-deletes a branch even if it has commits not merged anywhere else -- unlike "
     "the plain '-d' the ship skill uses for its already-merged post-PR cleanup. Confirm the "
     "branch's commits are actually safe to lose."),
    (lambda git: git.name in ("filter-branch", "filter-repo"),
     [r"\b(?:filter-branch|filter-repo)\b"],
     "This rewrites repository history wholesale. Confirm this is really intended -- it "
     "changes commit hashes for everything downstream and can't be undone once pushed."),
    (lambda git: git.name == "stash" and git.args[:1] in (["drop"], ["clear"]),
     [r"\bstash\b", r"\b(?:drop|clear)\b"],
     "This permanently discards stashed changes with no undo. Confirm the stash isn't still "
     "needed."),
    # A status has denied it already when it would discard a change. A dot asks with
    # --staged too, which only unstages: one ask too many is the safe direction.
    (lambda git: git.name == "restore" and (
        "." in git.args or git.has("wW", "--worktree")
        or any(arg.startswith("--pathspec-from-file") for arg in git.args)),
     [r"\brestore(?=\s|$)", r"(?:^|\s)(?:--worktree|-[wW]|--pathspec-from-file)(?=[\s=]|$)|"
                            r"\brestore\s(?:.*\s)?\.(?=\s|$)"],
     "'git restore' onto the working tree discards uncommitted changes with no undo -- the "
     "modern spelling of 'git checkout -- .', which this hook also catches. Confirm nothing "
     "uncommitted is about to be lost ('--staged .' only unstages but trips too; '--staged "
     "<file>' without a dot does not trip)."),
    (lambda git: git.name == "worktree" and git.args[:1] == ["remove"] and is_forced(git),
     [r"\bworktree(?=\s|$)", r"\bremove(?=\s|$)", FORCE],
     "'git worktree remove --force' deletes a worktree even when it holds uncommitted or "
     "unpushed changes -- plain 'remove' refuses those. Confirm the worktree has nothing "
     "unsaved (this is also the use-a-worktree skill's documented cleanup step, so it's "
     "expected then)."),
    (lambda git: git.name == "push" and git.has("", "--mirror"),
     [r"\bpush\b", r"(?:^|\s)--mirror(?=\s|$)"],
     "'git push --mirror' makes the remote exactly match local -- it deletes every remote "
     "branch and tag that does not exist locally, not just the refs named. Confirm that is "
     "really intended."),
)


# ---- sorting the commands -------------------------------------------------

# Programs that print or search, and run nothing that they are given.
DATA_PROGRAMS = {"[", "basename", "cat", "cmp", "cut", "date", "diff", "dirname", "echo",
                 "egrep", "false", "fgrep", "file", "grep", "head", "jq", "ls", "printf",
                 "pwd", "readlink", "realpath", "rg", "stat", "tail", "tee", "test", "tr",
                 "true", "uniq", "wc"}
GH_DATA = {"create", "comment", "edit", "view", "list", "close", "diff", "review", "checks"}
# Subcommands of git whose words are messages, patterns and names. The others can take a
# command, such as `rebase --exec` or `submodule foreach`.
GIT_DATA = {"add", "blame", "branch", "cherry-pick", "commit", "describe", "diff", "fetch",
            "grep", "log", "ls-files", "merge", "notes", "push", "rev-list", "rev-parse",
            "revert", "shortlog", "show", "stash", "status", "tag"}


def is_data(command):
    """Whether a command only prints or searches."""
    words = [word.text for word in command.words]
    if not command.words[0].sure:
        return False
    if words[0] == "gh":
        return words[1:2] == ["api"] or (words[1:2] in (["pr"], ["issue"], ["release"])
                                         and words[2:3] and words[2] in GH_DATA)
    if words[0] == "rg" and any(word.startswith(("--pre", "--hostname-bin"))
                                for word in words):
        return False
    return words[0] in DATA_PROGRAMS


SEPARATORS = re.compile(r"&&|\|\||[;|\n]")
GIT_IN_TEXT = re.compile(r"(?:^|[^\w-])git((?:\s+-[Cc]\s+\S+|\s+-\S+)*\s+[a-z][^;&|()<>]*)")
CD_IN_TEXT = re.compile(r"cd(?:\s+(.*))?$")
LITERAL = re.compile(r"[\w./:@=+,^%~-]+")


def read_text(text):
    """The `cd` and git commands in a text that can be code of any language. None of them
    is certain."""
    for part in SEPARATORS.split(text):
        part = part.strip()
        folder = CD_IN_TEXT.match(part)
        if folder:
            yield "cd", text_words(folder[1] or "")
            continue
        for match in GIT_IN_TEXT.finditer(part):
            yield "git", Git(text_words(match[1]), sure=False)


def text_words(text):
    words = [word.strip("'\"") for word in text.split()]
    return [Word(word, bool(LITERAL.fullmatch(word))) for word in words if word]


class Line:
    """A whole command line, sorted: `steps` are the `cd` and git commands in their order,
    `odd` is why it is not certain what the line does, or "", and `loose` is the text of
    everything that is no certain git command."""

    def __init__(self, text):
        self.steps, self.odd, self.loose = [], "", ""
        try:
            commands = read_commands(text)
        except Unsure as why:
            self.odd, self.loose = f"{why}", text
            self.steps = list(read_text(text))
            self.count = 2
            return
        self.count = len(commands)
        kinds = [self.kind_of(command) for command in commands]
        runs_data = "other" in kinds
        loose = []
        for command, kind in zip(commands, kinds):
            if kind == "other" or (kind == "data" and runs_data):
                text = "\n".join([command.raw, *command.data])
                loose.append(text)
                self.steps += read_text(text)
            elif kind == "cd":
                self.steps.append(("cd", command.words[1:]))
            elif kind == "git":
                self.add_git(command, loose)
            for code in command.code if kind != "other" else ():
                loose.append(code)
                self.steps += read_text(code)
            if not self.odd and not self.is_certain(command, kind):
                self.odd = (f"'{command.raw}' is outside the plain 'cd <path>' / 'git [-C "
                            "<path>] <subcommand> <args>' shapes the guard can follow")
        self.loose = "\n".join(loose)

    @staticmethod
    def kind_of(command):
        words = command.words
        if not words or not words[0].sure or ASSIGNMENT.match(command.raw):
            return "other"
        if words[0].text in ("cd", "set", "git"):
            return words[0].text
        return "data" if is_data(command) else "other"

    def add_git(self, command, loose):
        git = Git(command.words[1:])
        self.steps.append(("git", git))
        if not git.plain():
            loose.append(command.raw)
        # heredoc_data.py has taken out what is certain to be a message.
        for text in command.data:
            loose.append(text)
            self.steps += read_text(text)
        if git.options or git.name not in GIT_DATA:
            for word in command.words:
                if re.search(r"\s", word.text):
                    loose.append(word.text)
                    self.steps += read_text(word.text)

    @staticmethod
    def is_certain(command, kind):
        if command.redirected or command.code or not command.alone:
            return False
        if kind == "git":
            git = Git(command.words[1:])
            return git.plain() and (git.name in GIT_DATA or not any(
                re.search(r"\s", word.text) for word in git.words)
                or discard_of(git, None) is not None)
        if kind == "cd":
            return len(command.words) == 2 and command.words[1].sure
        return kind == "set" and all(
            re.fullmatch(r"[-+][a-zA-Z]+|[a-z]+", word.text) for word in command.words[1:])


SHELL_RM = re.compile(r"((?:^|[^\w-])(?:-exec|-execdir|-ok|-okdir|xargs|sudo|doas|command|exec|"
                      r"nohup|time|nice)|(?:^|[;&|(\n]))\s*rm(?=\s|$)")


def may_discard(text):
    """Whether a text has a word such as `reset` with its flag anywhere, as in git through a
    variable or an alias. The shell's own `rm` is not one: it is where the name of a program
    goes, or after a program that starts another one."""
    if re.search(r"\breset\b", text) and re.search(r"--ha(?:rd?)?\b", text):
        return True
    if re.search(r"\bcheckout\s+(?:--\s+)?\.(?=\s|$)", text):
        return True
    text = SHELL_RM.sub(r"\1 shellrm", text)
    return bool(re.search(r"\b(?:checkout|switch|clean|rm|mv)\b", text)
                and re.search(FORCE + r"|--discard-changes\b", text, re.M))


# ---- following the commands ----------------------------------------------

class Walk:
    """Goes through the git commands in their order, and asks git what each would lose."""

    def __init__(self, folder):
        self.folder = folder    # None when it is not known
        self.started = time.monotonic()
        self.lost = []          # (folder, the lines about it)
        self.unsure = ""        # why a command that discards could not be checked
        self.branch = ""        # why a branch that is moved could lose commits
        self.commits = ""       # which commits a reset would leave in no branch
        self.forget("")

    def forget(self, top):
        """What the commands before this one did in the same working tree, which the status
        and HEAD do not show yet."""
        self.top = top          # the working tree that the rest is about
        self.stashes = []       # the stashes that came back into it
        self.on = ""            # the branch that is checked out by then, "" for none
        self.tip = ""           # the commit that it is at by then, "" when not known
        self.target = ""        # where a reset without --hard has moved the branch

    def git(self, folder, *args):
        """What git prints, or None when it fails. It runs no program that the repository
        names, and takes no lock."""
        left = TIME_LIMIT - (time.monotonic() - self.started)
        if left <= 0:
            raise Unsure("found the command too long to check in time")
        environment = {name: value for name, value in os.environ.items()
                       if name not in REPOSITORY_VARIABLES}
        try:
            done = subprocess.run(
                ["git", "-c", "core.fsmonitor=false", "-c", "core.quotePath=off", "-C",
                 folder, "--no-optional-locks", *args],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                env=environment, timeout=left)
        except subprocess.TimeoutExpired:
            raise Unsure("found the command too long to check in time") from None
        except OSError:
            return None
        return None if done.returncode else done.stdout.decode(errors="replace")

    def commit(self, folder, name, kind="commit"):
        """The id of a commit or a tree, or None."""
        if not name or name.startswith("-"):
            return None
        return self.git(folder, "rev-parse", "-q", "--verify", f"{name}^{{{kind}}}")

    def go(self, steps):
        for kind, step in steps:
            if len(self.lost) >= SHOWN:
                return          # enough to deny it
            if kind == "cd":
                self.change_folder(step)
                continue
            try:
                self.look_at(step)
            except Unsure as why:
                self.unsure = str(why)
                if "in time" in self.unsure:
                    return

    def change_folder(self, words):
        self.folder = self.place(words[0] if len(words) == 1 else Word("", False)) \
            if words else os.path.expanduser("~")

    def place(self, word):
        """The folder that a word names, or None when it is not known."""
        if not word.sure or word.text in ("", "-"):
            return None
        if os.path.isabs(word.text):
            return word.text
        return self.folder and os.path.join(self.folder, word.text)

    def look_at(self, git):
        folder = self.place(git.folder) if git.folder else self.folder
        self.look_at_branch(git, folder)
        discard = discard_of(git, folder)
        if folder and git.name in ("reset", "checkout", "checkout-index", "switch", "stash"):
            self.start(folder)
            if discard and discard.lost == "tracked":
                self.look_at_commits(git, folder)
            self.follow(git, folder)
        if not discard:
            return
        if git.options:
            raise Unsure(f"'{git.shown}' passes git options before the subcommand that the "
                         "guard doesn't model")
        if not folder:
            raise Unsure(f"couldn't tell which repo '{git.shown}' runs in (a variable, "
                         "substitution or 'cd -' in the path; a variable is followed only "
                         "when the command assigns it a plain path at its start)")
        lines = self.what_goes(discard, folder)
        if lines:
            self.lost.append((folder, lines))

    def look_at_branch(self, git, folder):
        moved = moved_branch(git)
        if not moved or self.branch:
            return
        if not folder or not moved.sure or not git.plain():
            self.branch = f"the guard can't tell whether branch '{moved.text}' already exists"
        elif self.git(folder, "rev-parse", "--git-dir") is None:
            self.branch = f"the guard couldn't look up branch '{moved.text}' in {folder}"
        elif self.has_branch(folder, moved.text):
            self.branch = f"branch '{moved.text}' already exists"

    def has_branch(self, folder, name):
        return self.git(folder, "show-ref", "--verify", f"refs/heads/{name}") is not None

    def start(self, folder):
        """Forget the working tree that was followed, when this is another one."""
        top = (self.git(folder, "rev-parse", "--show-toplevel") or "").rstrip("\n")
        if top != self.top:
            self.forget(top)
            self.tip = "HEAD"
            self.on = (self.git(folder, "symbolic-ref", "-q", "--short", "HEAD") or "").strip()

    def follow(self, git, folder):
        """Note what a command changes for the ones after it."""
        if git.name == "stash":
            action, rest = git.args[:1], git.args[1:]
            names = [arg for arg in rest if not arg.startswith("-")]
            if action == ["pop"] or (action == ["branch"] and names):
                name = "".join(names[:1] if action == ["pop"] else names[1:2]) or "0"
                self.stashes.append(f"stash@{{{name}}}" if name.isdigit() else name)
        elif git.name == "reset":
            if not discard_of(git, folder):
                self.target = one_operand(git)
        elif git.has("bBcC", "--orphan", "--create", "--force-create"):
            self.on = ""        # a new one, and the old one keeps its commits
        else:
            name = one_operand(git)
            if name and self.has_branch(folder, name):
                self.on, self.tip, self.target = name, f"refs/heads/{name}", ""
            elif name == "-" or (name and self.commit(folder, name)):
                self.on = self.tip = self.target = ""

    def look_at_commits(self, git, folder):
        """Whether a reset leaves commits of the branch in no other branch, tag or remote
        branch. Then only the reflog has them. A target that does not exist makes the reset
        fail, so it loses none."""
        name, target = one_operand(git) if git.name == "reset" else "", self.target
        if name.startswith(("HEAD~", "HEAD^")):
            # From where the branch is by then, and not from where it is now.
            target = (self.target or self.tip) + name[len("HEAD"):]
        elif name not in ("", "HEAD", "@"):
            target = name
        commit = self.commit(folder, target)
        if not commit or not self.tip or self.commits:
            return
        others = [f"--exclude={self.on}"] if self.on else []
        count = self.git(folder, "rev-list", "--count", self.tip, "--not", commit.strip(),
                         *others, "--branches", "--tags", "--remotes")
        if count and count.strip() != "0":
            self.commits = (f"{count.strip()} commit(s) of {self.on or 'the detached HEAD'} "
                            "are in no other branch, tag or remote branch")

    def what_goes(self, discard, folder):
        """The lines of the status, and the files of a restored stash, that a command would
        overwrite or delete."""
        paths, source = discard.paths, discard.source
        if discard.lone and paths[0].sure and self.commit(folder, paths[0].text):
            return []           # a switch, which carries changes over or refuses
        if source and not (source.sure and self.commit(folder, source.text, "tree")):
            paths, source = [source, *(paths or [])] if paths is not None else None, None
        # Without a certain word for each path, the whole tree counts.
        scope = ["--", *(path.text for path in paths)] \
            if paths and all(path.sure for path in paths) else []
        lines = self.status(folder, {
            "tracked": ["-uno"], "untracked": ["-unormal"], "any": ["-uall", "--ignored"]}.get(
                discard.lost, ["-unormal", "--ignored"]), scope)
        if discard.side and not source and scope and self.in_conflict(folder):
            # The commits have both sides, and `checkout -m` makes the conflict again.
            lines = [line for line in lines
                     if line[:2] not in ("DD", "AU", "UD", "UA", "DU", "AA", "UU")]
        marks = {"untracked": ("??",), "ignored": ("??", "!!"), "only ignored": ("!!",)}
        lines = [line for line in lines if line[:2] in marks.get(discard.lost, (line[:2],))]
        if source:
            lines += self.overwritten(folder, source.text, scope)
        return lines + ["from the stash that comes back first: " + name
                        for name in self.restored(discard, folder, scope)]

    def status(self, folder, options, scope):
        printed = self.git(folder, "status", "--porcelain", "-z", *options, *scope)
        if printed is None:
            raise Unsure(f"'git status' failed in {folder}, so the tree's state is unknown")
        lines, fields = [], iter(printed.split("\0"))
        for field in fields:
            if field:
                lines.append(field)
                if "R" in field[:2] or "C" in field[:2]:
                    next(fields, "")            # the old name
        return lines

    def in_conflict(self, folder):
        return any(self.commit(folder, head) for head in (
            "REBASE_HEAD", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD"))

    def overwritten(self, folder, source, scope):
        """The untracked and ignored files that taking paths from a tree replaces."""
        there = self.git(folder, "ls-tree", "-r", "-z", "--name-only", "--full-tree", source)
        if there is None:
            raise Unsure(f"'git status' failed in {folder}, so the tree's state is unknown")
        names = set(there.split("\0"))
        return [line for line in self.status(
            folder, ["-uall", "--ignored=traditional"], scope)
            if line[:2] in ("??", "!!") and line[3:] in names]

    def restored(self, discard, folder, scope):
        """The files of the stashes that came back which a command would discard."""
        names = []
        for stash in self.stashes:
            if stash.startswith("-"):
                continue
            if discard.lost == "tracked":
                printed = self.git(folder, "diff", "--name-only", "-z", f"{stash}^1", stash,
                                   *(scope or ["--"]))
            else:
                printed = self.git(folder, "ls-tree", "-r", "-z", "--name-only", f"{stash}^3")
            names += filter(None, (printed or "").split("\0"))
        return names


# ---- the answer -----------------------------------------------------------

def deny_dirty(lost):
    """The answer for a command that would discard something."""
    listing, count = [], 0
    for folder, lines in lost:
        count += len(lines)
        listing += [f"in {folder}:", *(f"  {printable(line)}" for line in lines)]
    more = f"\n  ... ({count} dirty paths in all)" if count > SHOWN else ""
    shown = "\n".join(listing[:SHOWN + 1])
    return answer(
        "deny",
        f"⛔ DESTRUCTIVE GIT COMMAND DENIED: dirty tree ({count} path(s)); the agent was told "
        "to ask you first.",
        "This git command would discard uncommitted work -- the working tree is dirty "
        f"({count} path(s), from git status --porcelain):\n{shown}{more}\n"
        "Denied rather than asked: an ask is a silent no-op under auto permission mode. Do "
        "not retry around this. Ask the user whether these changes can be lost -- they may "
        "be another session's work in a shared checkout -- or commit/stash them first.")


def printable(line):
    """The name of a file cannot start a new line or control the terminal."""
    return "".join(sign if sign.isprintable() else "?" for sign in line)


def answer(decision, message, reason):
    # The systemMessage reaches the person, and additionalContext the agent.
    return {"systemMessage": message, "hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": decision,
        "permissionDecisionReason": reason, "additionalContext": reason}}


def inherited():
    """Why the status is not about the repository that git will use, or ""."""
    names = [name for name in REPOSITORY_VARIABLES if os.environ.get(name)]
    return (f"runs with {', '.join(names)} set in its environment, so git acts on the repo "
            "that names rather than the one checked") if names else ""


def reason_to_ask(line, walk):
    """(why the person has to be asked, whether it is a routine step) or ("", False)"""
    if walk.unsure:
        return (f"This git command discards uncommitted work if the tree is dirty, and the "
                f"guard {walk.unsure}. Run 'git status --short' in that repo first; if "
                "anything is listed that isn't yours to drop, stop and ask the user."), False
    if walk.branch:
        return ("This resets a branch pointer ('checkout -B' / 'switch -C' / 'branch -f' / "
                f"'branch -M|-C' / 'update-ref') and {walk.branch}. Commits only on its "
                "current tip stop being reachable from any branch. Confirm they are safe to "
                "drop, or create a new branch instead."), False
    if walk.commits:
        return (f"This moves a branch back, and {walk.commits}. Only the reflog has them "
                "afterwards. Confirm that they can go, or make a branch or a tag there "
                "first."), False
    gits = [step for kind, step in line.steps if kind == "git"]
    for fits, patterns, reason in ASKS:
        git = next((git for git in gits if fits(git)), None)
        if git or (line.loose and all(re.search(pattern, line.loose, re.M)
                                     for pattern in patterns)):
            return reason, line.count == 1 and is_routine(git)
    return "", False


def is_routine(git):
    """Two steps that skills run as cleanup: deleting a remote branch that is not a trunk,
    and removing a worktree."""
    if not git:
        return False
    if deletes_on_remote(git):
        return not any(re.split("[:/]", arg)[-1] in TRUNKS for arg in git.args)
    return git.name == "worktree"


def asks_hold(payload):
    """Whether the program that runs the hook waits for the person when a hook asks. ZCode
    does not. It adds fields of its own, in camelCase, to the input. An environment variable
    would not do: Claude Code that was started from a ZCode terminal inherits it."""
    given = os.environ.get("GUARD_ASK_ENFORCED", "")
    if given in ("0", "1"):
        return given == "1"
    return "hookEventName" not in payload and "transcriptPath" not in payload


def resolved(command):
    """The command without the text of a commit message in a heredoc, and with the variables
    that it assigns at its start. Both modules leave what they are not sure of."""
    if "<<" in command:
        from heredoc_data import strip
        command = strip(command)
    if "$" in command and re.search(r"(?:^|[\s;&])[a-z_][a-z0-9_]*=", command):
        from shell_vars import resolve
        command = resolve(command)
    return command


def decide(payload):
    """The answer of the hook, or None."""
    given = payload.get("tool_input")
    command = given.get("command") if isinstance(given, dict) else None
    # A word of git, or a word such as `reset` for git through a variable.
    if not isinstance(command, str) or not re.search(
            r"git|reset|checkout|switch|clean|\brm\b|\bmv\b|push|branch|stash|restore|"
            r"worktree|reflog|filter-repo|update-ref|read-tree|\bgc\b", command):
        return None
    line = Line(resolved(command))
    folder = payload.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    walk = Walk(folder)
    walk.go(line.steps)
    if walk.lost:
        return deny_dirty(walk.lost)
    discards = any(kind == "git" and discard_of(step, None) for kind, step in line.steps) \
        or may_discard(line.loose)
    if discards:
        walk.unsure = walk.unsure or line.odd or inherited()
    elif not walk.unsure.endswith("in time"):
        walk.unsure = ""
    moved = next((branch for kind, step in line.steps if kind == "git"
                  for branch in [moved_branch(step)] if branch), None)
    if moved and not walk.branch and (line.odd or inherited()):
        walk.branch = f"the guard can't tell whether branch '{moved.text}' already exists"
    reason, routine = reason_to_ask(line, walk)
    if not reason:
        return None
    decision = "ask"
    if not asks_hold(payload) and not routine:
        decision = "deny"
        reason += ("\n\nDenied rather than asked: this harness does not enforce an ask, so a "
                   "deny is the only pause that holds. Do not retry around this. Stop and "
                   "report; if the command is really intended, the user can run it by hand.")
    return answer(decision, f"⚠️  DESTRUCTIVE GIT COMMAND: {reason}", reason)


def main():
    payload = json.loads(sys.stdin.buffer.read().decode(errors="replace"))
    try:
        found = decide(payload) if isinstance(payload, dict) else None
    except Exception as error:  # An error here must not look like a clean check.
        reason = (f"git-guard stopped with an error ({type(error).__name__}: {error}), so this "
                  "command was NOT checked for destructive git actions. Confirm what it does.")
        found = answer("ask", f"⚠️  {reason}", reason)
    if found:
        sys.stdout.buffer.write((json.dumps(found, ensure_ascii=False) + "\n").encode(
            errors="replace"))


if __name__ == "__main__":
    main()
