---
name: guards-without-hooks
description: Asks the repository's guard hooks about a shell command by hand, for a program that does not run the hooks itself.
when_to_use: Working in a program other than Claude Code, or with a shell tool other than Bash, in a repository that has guard hooks. Also when a skill needs bash-guards and you are not sure that the hooks run.
---

# Asking the guard hooks by hand

**Form:** procedure

## Applies to

Use this skill when both of these are true:

- The repository has hooks that check shell commands. They are in the `PreToolUse` part of
  `.claude/settings.json`.
- Nothing runs them for you. Claude Code runs them, but only for commands of its `Bash` tool,
  and only in a session that started in this repository. Other programs, and other tools that
  run a command, do not, unless the repository says so.

"bash-guards" is a name for all of these hooks together. A skill with the line
`**Needs:** bash-guards` expects them to run.

Do not use it in Claude Code with the `Bash` tool, in a session that started in this
repository. The hooks run there already.

## Why this exists

A guard hook stops a command that would destroy work or print a secret. If the hooks do not
run, there is no error: the command runs without a check. This skill replaces a part of that
protection, but only if you follow it for each command.

## Before you start

`<repo>` is the checkout that you are working in, and `<skill>` is the folder that contains
this file. Read whichever of these files exists, and follow it where it differs from this
one. `<top>` is what `git -C <repo> rev-parse --show-toplevel` prints:

- `<top>/.helen/skills/extensions/guards-without-hooks.md`
- `<top>/.agents/.helen/skills/extensions/guards-without-hooks.md`

The extension can name a shorter command for the script, and the commands that the hooks of
this repository look for. Without an extension, use the list in step 2.

## Steps

1. **Tell the user once, at the start**, that this program does not run the hooks of the
   repository, that you will ask them by hand, and that this protects less.

2. **Ask the hooks before each command that they could stop.** Without an extension, those
   are the commands that change the state of git, delete files, build or deploy something, or
   read a secret.

   ```sh
   python3 <skill>/scripts/guard_check.py --repo <repo> -- '<the exact command>'
   ```

   Give the command as one quoted string. The script does not run it. If the command would
   run in another folder, add `--cwd <folder>`.

3. **Do what the exit status says:**

   | Exit status | Meaning | What to do |
   | --- | --- | --- |
   | 0 | no hook objects. Reminders can be printed | read the reminders, and run the command |
   | 2 | a hook denies the command | do not run it. Do what the reason says |
   | 3 | a hook wants the user to be asked | give the user the reason, and run the command only if they agree |
   | 4 | the command was not fully checked | tell the user why before you run it |

4. **Run exactly the command that you asked about.** If you change it, ask the hooks again.

## What this does not cover

- If you do not ask, nothing stops you.
- The script asks only the hooks that run before a shell command. It does not ask the hooks
  that read the output of a command, or the ones for other tools. Keep secrets out of the
  output yourself.
- The script reads only `.claude/settings.json`. It does not ask a hook from
  `.claude/settings.local.json`, from the user's own settings or from a plugin.
- The hooks read the text of a command. They do not see what a script does when it runs.

## If something fails

- **The exit status is 2 and the output starts with `usage:`.** The script was called with
  wrong options, and it asked no hook. Correct the call.
- **The exit status is 4 because `jq` is missing.** Many hooks need it. Ask the user to
  install it.
- **The exit status is 4 because an entry was refused.** The script runs only a script in
  `.agents/hooks/` or `.claude/hooks/` that has no arguments, because the settings can come
  from a repository that nobody has checked. Read what the entry does, and tell the user that
  this hook was not asked.
- **The exit status is 4 because there is no hook for `Bash`.** The repository has no guard.
  Follow the rules in its `AGENTS.md`, and ask the user before a command that can destroy
  something.

_Version: 2_
_Last modified: 2026-12-27_
