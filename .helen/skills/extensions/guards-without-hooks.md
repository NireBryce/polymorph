# guards-without-hooks in polymorph

- **Step 2:** ask about each git command that changes something. The hook `git-guard` is the only
  one here that checks commands.
- `just scenarios` replays recorded commands through the same hook. It tests the hook, and does
  not replace asking about the command that you want to run.
- This skill asks the hooks by hand, and `polymorph equip` writes a configuration so that a harness
  runs them itself. Whether a harness does that is known only when its mapping has `verified`, so
  keep asking by hand until then.
