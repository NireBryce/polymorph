set positional-arguments

# List the recipes
default:
    @just --list

# The unit tests
test:
    PYTHONPATH=src python3 -m unittest discover -s tests

# The agent hook fixtures (.agents/hooks, .githooks): bash, jq and git against throwaway repos; about a minute
guards-test:
    python3 tests/hooks/test_guards.py

# nix flake check: builds the package and runs the tests in the sandbox (git add new files first)
check:
    nix flake check

# Mechanical doc checks: skills listed, links resolve, every CLI subcommand documented, banner, no home paths, YAML values YAML can parse, steps of skills that exist
docs:
    python3 tests/docs.py
    python3 .agents/checks/step_refs.py

# Each skill of this repo ends with a version and a date; fails when one changed and its version did not
stamps:
    python3 .agents/checks/skill_stamps.py check --base origin/experimental

# Set the version and the date of each skill of this repo that changed
stamps-update:
    python3 .agents/checks/skill_stamps.py update --base origin/experimental

# Byte-compile, stdlib-only imports, no committed build output, no kaomoji or text faces, no new one-letter names
lint:
    python3 -m compileall -q src tests scripts
    python3 tests/lint.py
    python3 .agents/checks/no_faces.py check
    python3 .agents/checks/short_names.py check

# List every one-letter name (short-names list [PATH...]), or rewrite the shrink-only baseline (short-names update)
short-names *args:
    python3 .agents/checks/short_names.py "$@"

# Rewrite docs/usage.md and man/polymorph.1 from the real argparse parser
reference:
    python3 scripts/gen_reference.py

# Fail if docs/usage.md or man/polymorph.1 differ from the parser
reference-check:
    python3 scripts/gen_reference.py --check

# Dogfood: the tool reads its own repo. Fails on an invalid shipped mapping, a
# failed fixture, or a new gap in this repo's own agent layout (the basecamp
# store and its symlinks must stay fully honoured).
self-check:
    python3 scripts/self_check.py

# Replay .polymorph/basecamp/scenarios.toml's hook scenarios against this repo's own guard (guards-test runs them too); skill scenarios are listed, not run
scenarios:
    PYTHONPATH=src python3 -m polymorph manage scenarios

# Add, read, archive, prune, flag or resolve agent-log entries (vendor/backchannel; style guide in NireBryce/backchannel); try `just agent-log read`
agent-log *args:
    python3 vendor/backchannel/agent_log.py "$@"

# Re-run the agent log's rules over the committed archive; fails on a bad line or an unresolved flag
agent-log-check:
    python3 vendor/backchannel/agent_log.py check

# Copy the agent log from the backchannel commit flake.lock pins into vendor/backchannel (--check: compare only); after nix flake update backchannel
vendor-backchannel *args:
    python3 scripts/vendor_backchannel.py "$@"

# What github.com/NireBryce/helen writes here: check the copies, or fetch newer versions of all of it (`just helen sync --all --update`, network)
helen *args:
    python3 .helen/helen.py "$@"

# What is due here: newer files in helen, old dates, open pull requests (skill repo-status; network, or `--offline`)
repo-status *args:
    python3 .helen/skills/remote/repo-status/scripts/repo_status.py "$@"

# Fail if a shared skill's copy was edited or its link is missing
helen-check:
    python3 .helen/helen.py check

# Everything CI runs. Without just: python3 scripts/run_recipe.py preflight
preflight: test guards-test docs stamps lint check self-check agent-log-check helen-check

# Point git at .githooks (pre-commit runs docs and lint; commit-msg fixes the Claude trailer and refuses faces)
install-hooks:
    git config core.hooksPath .githooks

# Wait for CI on a PR's (or branch's) head commit; exit 0 only when it succeeded and the PR is CLEAN
ci-wait *args:
    python3 scripts/ci_wait.py "$@"

# Wait for CI, check that a PR can land on experimental, and print the ship-land command; changes nothing (script from helen)
ship-ready pr *args:
    python3 .helen/skills/remote/ship/scripts/ship.py ready "$@"

# On a yes only: merge the head that ship-ready showed, close the issues its body says it Closes, fast-forward its base branch, delete the branch and its worktree
ship-land pr *args:
    python3 .helen/skills/remote/ship/scripts/ship.py land "$@"
