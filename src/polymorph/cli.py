"""polymorph command line."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .canon import Canon  # noqa: F401  (re-export convenience)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="polymorph")
    sub = parser.add_subparsers(dest="cmd", required=True)

    manage_parser = sub.add_parser("manage", help="maintainer half: keep the basecamp and generate harness configs")
    manage_subparsers = manage_parser.add_subparsers(dest="mcmd", required=True)

    generate_parser = manage_subparsers.add_parser("generate", help="write harness configs from .agents/settings.json")
    generate_parser.add_argument("--repo", default=".", help="repository root (default .)")
    generate_parser.add_argument("--harness", action="append", default=None, help="harness to generate for; repeatable (default: those enabled in .polymorph/basecamp/config.toml)")
    generate_parser.add_argument("--check", action="store_true", help="exit 1 on drift, write nothing")
    generate_parser.add_argument("--mappings", default=None, help="directory of mappings to load; must be trusted (see --trust-dir)")
    generate_parser.add_argument("--trust-dir", action="append", default=[], help="additional directory mappings may be loaded from; repeatable")

    check_parser = manage_subparsers.add_parser("check", help="static analysis of the repo's agent config (runs nothing, writes nothing)")
    check_parser.add_argument("--repo", default=".", help="repository root (default .)")
    check_parser.add_argument("--harness", action="append", default=None, help="harness to check; repeatable (default: those enabled in .polymorph/basecamp/config.toml)")
    check_parser.add_argument("--format", choices=["text", "json", "sarif"], default="text", help="output format (default text)")
    check_parser.add_argument("--strict", action="store_true", help="warnings also fail the run")

    validate_parser = manage_subparsers.add_parser("validate", help="validate a mapping file")
    validate_parser.add_argument("file", help="path of the mapping TOML to validate")

    conformance_parser = manage_subparsers.add_parser("conformance", help="run fixtures against mappings")
    conformance_parser.add_argument("--harness", default=None, help="replay only this harness's fixtures (default: all)")

    scenarios_parser = manage_subparsers.add_parser("scenarios", help="replay the hook scenarios in .polymorph/basecamp/scenarios.toml against the repo's hook scripts (runs them; no model, no harness)")
    scenarios_parser.add_argument("--repo", default=".", help="repository root (default .)")
    scenarios_parser.add_argument("--harness", default="claude", help="harness whose mapping sets the GUARD_* variables the hooks see (default claude)")

    adopt_parser = manage_subparsers.add_parser("adopt", help="move agent files at rest into the basecamp store and symlink them back")
    adopt_parser.add_argument("--repo", default=".", help="repository root (default .)")
    adopt_parser.add_argument("--dry-run", action="store_true", help="report what would move and link; write nothing")
    adopt_parser.add_argument("--no-links", action="store_true",
                    help="do not create the symlinks harnesses need (CLAUDE.md, .claude/skills, .claude/rules)")

    equip_parser = sub.add_parser("equip", help="the onboarding run: write the loadout and report honoured surface, gaps and the env contract")
    equip_parser.add_argument("--repo", default=".", help="repository root (default .)")
    equip_parser.add_argument("--harness", required=True, help="harness to equip")
    equip_parser.add_argument("--dry-run", action="store_true", help="write nothing; report what equip would do")
    equip_parser.add_argument("--no-links", action="store_true",
                   help="report gaps only; do not create the symlinks this harness needs")
    equip_parser.add_argument("--gitignore", action="store_true",
                   help="contributor posture: append the marked regenerable-artifacts section to .gitignore")
    equip_parser.add_argument("--kinds", default=None, metavar="A,B",
                   help="equip only these kinds (settings, hooks, skills, rules, memory, claude_dir); "
                        "the hook config is written only when settings or hooks is among them (default: every kind)")

    adapter_parser = sub.add_parser("adapter", help="run a hook script through a harness adapter")
    adapter_parser.add_argument("--harness", required=True, help="harness whose mapping translates the payload")
    adapter_parser.add_argument("--mappings", default=None, help="directory of mappings to load; must be trusted (see --trust-dir)")
    adapter_parser.add_argument("--trust-dir", action="append", default=[], help="additional directory mappings may be loaded from; repeatable")
    adapter_parser.add_argument("--repo", default=None, help="repository root (default: the nearest directory above the working directory with .agents/)")
    adapter_parser.add_argument("--timeout", type=float, default=None,
                   help="seconds before the hook is killed (default 60); a killed hook blocks the call, unless --fail-open")
    adapter_parser.add_argument("--fail-open", action="store_true",
                   help="on an adapter or hook fault, let the call run with a NOT-checked message (default: block it)")
    adapter_parser.add_argument("script", nargs="+", help="after `--`: hook script (and args)")

    record_parser = sub.add_parser("record-skill-load", help="append one skill-load line to a log (a generated hook runs it; always exits 0)")
    record_parser.add_argument("--harness", required=True, help="harness whose mapping's [skill_load] says where the skill name is")
    record_parser.add_argument("--repo", default=None, help="repository root (default: the nearest directory above the working directory with .agents/)")
    record_parser.add_argument("log", help="after `--`: the JSONL file to append to")

    inventory_parser = sub.add_parser("inventory", help="the repo's discover-and-report surface and each harness's gaps")
    inventory_parser.add_argument("--repo", default=".", help="repository root (default .)")
    inventory_parser.add_argument("--harness", action="append", default=None, metavar="NAME",
                   help="coverage tables to report (default: every table found)")
    inventory_parser.add_argument("--json", dest="as_json", action="store_true", help="machine-readable output")

    env_parser = sub.add_parser("env", help="emit the env contract from .polymorph/basecamp/env.toml, or run a command under it")
    env_parser.add_argument("--repo", default=".", help="repository root (default .)")
    env_parser.add_argument("--harness", default=None, metavar="NAME", help="harness whose session markers to emit")
    env_parser.add_argument("--exec", dest="exec_cmd", default=None, metavar="CMD",
                   help="run CMD under sh -c with the contract applied, and exit with its status")

    from .capture import build_parser as _capture_parser
    _capture_parser(sub)

    discover_parser = sub.add_parser("discover", help="log a harness's hook payloads and draft a mapping")
    discover_subparsers = discover_parser.add_subparsers(dest="dcmd", required=True)
    init_parser = discover_subparsers.add_parser("init", help="add a catch-all logger hook to a config, keeping the hooks already there")
    init_parser.add_argument("--harness", required=True, help="harness name; names the log file")
    init_parser.add_argument("--config-path", required=True, help="the harness config file to add the logger hook to")
    init_parser.add_argument("--event-name", default="PreToolUse", help="native event to hook (default PreToolUse)")
    init_parser.add_argument("--matcher", default="*", help="tool matcher for the hook (default *)")
    init_parser.add_argument("--shape", default="claude-settings", choices=["claude-settings", "claude-like"],
                    help="claude-settings: hooks.<Event> (Claude Code, its SDK); claude-like: ZCode")
    init_parser.add_argument("--log-dir", default=None, help="absolute log directory (default ./.polymorph/discovery; required with --full)")
    init_parser.add_argument("--env-be-very-careful", dest="env", action="store_true", help="WARNING: makes the logger read the process environment and record the NAMES (never values) of PROJECT/WORKSPACE/HARNESS-like variables, visibly baked into the hook command")
    init_parser.add_argument("--full", action="store_true",
                    help="log raw payloads (commands, paths, contents); default is redacted. Needs --log-dir "
                         "and the long flag below, then asks you to type yes")
    init_parser.add_argument("--i-really-want-this-in-the-repo-raw", "--i-really-want-this-in-the-repo",
                    dest="raw_in_repo", action="store_true",
                    help="required with --full: accept a plain-text raw log (then type yes when asked)")
    log_parser = discover_subparsers.add_parser("log", help="append stdin to a JSONL log (always exits 0, silent)")
    log_parser.add_argument("--out", required=True, help="JSONL file to append one line to")
    log_parser.add_argument("--env-be-very-careful", dest="env", action="store_true", help="log names (never values) of PROJECT/WORKSPACE/HARNESS-like env vars")
    log_parser.add_argument("--full", action="store_true",
                    help="log raw payloads; default replaces values with {type, length}")
    log_parser.add_argument("--plugin-version", default=None, metavar="V",
                    help="provenance: the calling plugin's version; kept verbatim when short and shell-free, else <invalid>")
    log_parser.add_argument("--location", default=None, metavar="LOC",
                    help="provenance: where the calling session runs (e.g. ctx.location); same rule")
    reload_check_parser = discover_subparsers.add_parser("reload-check", help="test whether a running harness re-reads hook edits")
    reload_check_parser.add_argument("--config-path", required=True, help="the harness config file under test")
    reload_check_parser.add_argument("--scratch-log", required=True, help="log file the temporary hook writes to")
    reload_check_parser.add_argument("--finish", action="store_true", help="report, then remove the temporary hook")
    reload_check_parser.add_argument("--event-name", default="PreToolUse", help="native event to hook (default PreToolUse)")
    reload_check_parser.add_argument("--matcher", default="*", help="tool matcher for the hook (default *)")
    reload_check_parser.add_argument("--shape", default=None, choices=["claude-settings", "claude-like"],
                    help="default: detected from the existing file")
    summary_parser = discover_subparsers.add_parser("summary", help="table of keys, tools and counts in a discovery log")
    draft_parser = discover_subparsers.add_parser("draft", help="print a draft mapping from a discovery log")
    draft_parser.add_argument("--name", required=True, help="name of the drafted mapping")
    for listed_parser in (summary_parser, draft_parser):
        listed_parser.add_argument("file", help="discovery log (JSONL)")
        listed_parser.add_argument("--include", action="append", default=[], metavar="EVENT",
                        help="also use lines of this event (repeatable); default is tool events only")
        listed_parser.add_argument("--event", action="append", default=[], metavar="EVENT",
                        help="use only lines of this event (repeatable), replacing the tool-event default")
    probe_parser = discover_subparsers.add_parser("probe", help="drive a scripted session to observe capability flags live")
    from .probe import DEFAULT_STEP_TIMEOUT, DEFAULT_TOTAL_TIMEOUT
    probe_parser.add_argument("--harness", required=True, help="driver name with a probe adapter (see docs)")
    probe_parser.add_argument("--into", default=None, metavar="DRAFT.toml",
                    help="replace the [capabilities] block of this draft (default: print only)")
    probe_parser.add_argument("--yes", action="store_true", help="skip the question (required when stdin is not a terminal)")
    probe_parser.add_argument("--keep", action="store_true", help="keep the scratch directory afterwards")
    probe_parser.add_argument("--full", action="store_true", help="log raw payloads; default is redacted. Needs --keep")
    probe_parser.add_argument("--step-timeout", type=float, default=DEFAULT_STEP_TIMEOUT, metavar="SECONDS",
                    help="kill a probe run after this many seconds (default %(default)s)")
    probe_parser.add_argument("--total-timeout", type=float, default=DEFAULT_TOTAL_TIMEOUT, metavar="SECONDS",
                    help="skip the remaining probe runs after this many seconds (default %(default)s)")
    return parser


def _cmd_discover(args) -> int:
    from . import discover

    if args.dcmd == "log":
        discover.log_stdin(args.out, redact=not args.full, env=args.env,
                           plugin_version=args.plugin_version, location=args.location)
        return 0
    if args.dcmd == "init":
        if args.full:
            discover.require_out_for_full(True, args.log_dir is not None, "--log-dir")
            discover.confirm_full(args.log_dir, args.raw_in_repo, "--log-dir")
        written_config = discover.init_config(args.harness, args.config_path, args.event_name, args.matcher,
                                              shape=args.shape, log_dir=args.log_dir, redact=not args.full, env=args.env)
        print(f"wrote {written_config}")
        return 0
    if args.dcmd == "summary":
        print(discover.summarize(args.file, args.include, args.event), end="")
        return 0
    if args.dcmd == "probe":
        from . import probe
        return probe.run(args)
    if args.dcmd == "reload-check":
        if args.finish:
            seen, report_text = discover.reload_check_finish(args.config_path, args.scratch_log)
            print(report_text)
            return 0 if seen else 1
        print(discover.reload_check_start(args.config_path, args.scratch_log, args.event_name,
                                          args.matcher, shape=args.shape))
        return 0
    print(discover.draft_mapping(args.file, args.name, args.include, args.event), end="")
    return 0


_RUNNING_SESSIONS_WARNING = ("sessions already running will not load the new hooks; restart the session "
                             "(observed on zcode 2026-11-04; other harnesses may differ)")


def _cmd_generate(args) -> int:
    from .generate import generate

    results = generate(args.repo, args.harness, args.check, args.mappings, args.trust_dir)
    if not results:
        print("no targets: pass --harness or list them in .polymorph/basecamp/config.toml", file=sys.stderr)
        return 2
    from .decisions import format_question

    drift = False
    pending = 0
    for result in results:
        if result.undecided:
            pending += len(result.undecided)
            print(f"[{result.harness}] NOT WRITTEN {result.path}: {len(result.undecided)} undecided")
        else:
            state = "DRIFT" if result.drift else "ok"
            verb = "would write" if (args.check and result.drift) else ("wrote" if result.drift else "unchanged")
            print(f"[{result.harness}] {verb} {result.path} ({state})")
            if not args.check:
                print(f"  warning: {_RUNNING_SESSIONS_WARNING}")
        for warning in result.warnings:
            print(f"  warning: {warning}")
        for undecided_item in result.undecided:
            for line in format_question(result.harness, undecided_item, result.native_events):
                print(line)
        for applied_decision in result.applied:
            print(f"  {'weakened' if applied_decision.weakening else 'decided'}: {applied_decision.id} = {applied_decision.choice}: {applied_decision.text}")
        for stale_id in result.stale:
            print(f"  warning: stale decision {stale_id} (matches nothing now)")
        for note in result.notes:
            print(f"  note: {note}")
        for unmapped_setting in result.unmapped:
            print(f"  unmapped setting: {unmapped_setting}")
        drift = drift or result.drift
    if pending:
        print(f"{pending} undecided item(s): nothing written for the targets above; answer them and run again")
        return 3
    return 1 if (args.check and drift) else 0


def _cmd_capture(args) -> int:
    from . import capture

    return capture.run(args)


def _gap_line(kind: str, path: str, reason: str, fix: str) -> str:
    line = f"  - {kind} {path}: {reason}"
    return line + (f" -- {fix}" if fix else "")


def _cmd_inventory(args) -> int:
    from . import inventory

    repo = Path(args.repo)
    repo_inventory = inventory.read_inventory(repo)
    names = args.harness if args.harness else inventory.available_tables(repo)
    tables: dict[str, dict | None] = {}
    gaps: list[dict] = []
    for name in names:
        coverage = inventory.load_coverage(name, repo)
        if coverage is None:
            tables[name] = None
            continue
        tables[name] = {"skills": coverage.skills, "rules": coverage.rules,
                        "memory": list(coverage.memory), "claude_dir": coverage.claude_dir}
        for gap in inventory.gaps(repo_inventory, coverage, repo):
            gaps.append({"harness": gap.harness, "kind": gap.kind, "path": gap.path,
                         "reason": gap.reason, "reads": list(gap.reads), "fix": gap.fix})
    if args.as_json:
        import json

        print(json.dumps({
            "inventory": {kind: [{"path": entry.path, "target": entry.target} for entry in repo_inventory.kind(kind)]
                          for kind in inventory.KINDS},
            "gaps": gaps,
        }, indent=2))
        return 0
    for kind in inventory.KINDS:
        entries = repo_inventory.kind(kind)
        print(f"{kind}: {len(entries)}")
        for entry in entries:
            suffix = f" -> {entry.target}" if entry.target else ""
            print(f"  - {entry.path}{suffix}")
    for name in names:
        if tables[name] is None:
            print(f"gaps for {name}: no coverage table; nothing is known")
            continue
        found = [gap for gap in gaps if gap["harness"] == name]
        print(f"gaps for {name}: {len(found)}")
        for gap in found:
            print(_gap_line(gap["kind"], gap["path"], gap["reason"], gap["fix"]))
    return 0


def _cmd_adopt(args) -> int:
    from .adopt import adopt

    result = adopt(args.repo, args.dry_run, not args.no_links)
    verb = "would move" if args.dry_run else "moved"
    for moved_entry in result.moved:
        print(f"{verb} [{moved_entry.kind}] {moved_entry.path} -> {moved_entry.store}")
    for kind, path, points in result.already:
        print(f"already [{kind}] {path} -> {points}")
    for kind, path in result.absent:
        print(f"absent [{kind}] {path}")
    for kind, path, reason in result.refused:
        print(f"refused [{kind}] {path}: {reason}")
    link_verb = "would link" if args.dry_run else "linked"
    for link in result.linked:
        print(f"{link_verb} [{link.harness}] {link.path} -> {link.target}")
    for harness, path, reason in result.link_refused:
        print(f"link refused [{harness}] {path}: {reason}")
    moved_count = len(result.moved)
    print(f"{moved_count} moved, {len(result.already)} already adopted, {len(result.absent)} absent, {len(result.refused)} refused, "
          f"{len(result.linked)} linked, {len(result.link_refused)} link(s) refused")
    return 0 if result.ok() else 1


def _cmd_env(args) -> int:
    from .env import contract_lines, load_env, run_exec

    if args.exec_cmd is not None:
        return run_exec(args.repo, args.harness, args.exec_cmd)
    facts = load_env(args.repo)
    if args.harness is not None and args.harness not in facts.harness:
        from .env import _harness_known

        if not _harness_known(Path(args.repo), args.harness, facts):
            raise ValueError(f"unknown harness {args.harness!r}: no [harness.{args.harness}] in env.toml and no mapping")
    print("\n".join(contract_lines(facts, args.harness)))
    return 0


def _cmd_equip(args) -> int:
    from .equip import equip

    kinds = None if args.kinds is None else [name.strip() for name in args.kinds.split(",") if name.strip()]
    result = equip(args.repo, args.harness, args.dry_run, args.gitignore, not args.no_links, kinds)
    verb = "would write" if args.dry_run else "wrote"
    for path in result.written:
        print(f"[{result.harness}] {verb} {path}")
    for path in result.unchanged:
        print(f"[{result.harness}] unchanged {path}")
    for path in result.not_written:
        print(f"[{result.harness}] NOT WRITTEN {path}: {result.undecided} undecided (polymorph manage generate prints the questions)")
    if not args.dry_run and (result.written or result.unchanged):
        print(f"[{result.harness}] warning: {_RUNNING_SESSIONS_WARNING}")
    for warning in result.warnings:
        print(f"[{result.harness}] warning: {warning}")
    for note in result.notes:
        print(f"[{result.harness}] note: {note}")
    link_verb = "would link" if result.dry_run else "linked"
    for link in result.linked:
        print(f"[{result.harness}] {link_verb} {link.path} -> {link.target}")
    for harness, path, reason in result.link_refused:
        print(f"[{result.harness}] link refused {path}: {reason}")
    if result.coverage_known:
        print(f"[{result.harness}] honoured surface:")
        for kind, path in result.honoured:
            print(f"  - {kind} {path}")
        print(f"[{result.harness}] gaps (will be silently ignored): {len(result.gaps)}")
        for gap in result.gaps:
            print(_gap_line(gap.kind, gap.path, gap.reason, gap.fix))
    else:
        print(f"[{result.harness}] coverage: no coverage table; nothing is known about what this harness honours")
    if result.env_error:
        print(f"[{result.harness}] env: env.toml is invalid, no env contract emitted: {result.env_error}")
    elif result.env_lines is None:
        print(f"[{result.harness}] env: no env.toml; no env contract emitted")
    else:
        print(f"[{result.harness}] env contract:")
        for line in result.env_lines:
            print(f"  {line}")
    if result.manifest_written:
        print(f"[{result.harness}] manifest: .polymorph/basecamp/loadout.toml")
    print(f"[{result.harness}] posture: {result.posture}")
    if result.gitignore_suggested and not result.gitignore_appended:
        print(f"[{result.harness}] gitignore: issued artifacts are regenerable; pass --gitignore to append:")
        for line in result.gitignore_suggested:
            print(f"  {line}")
    if result.gitignore_appended:
        print(f"[{result.harness}] gitignore: appended the marked regenerable-artifacts section")
    return 0


def _cmd_check(args) -> int:
    from . import check

    findings = check.run_check(args.repo, args.harness)
    sys.stdout.write(check.FORMATS[args.format](findings))
    return check.exit_code(findings, args.strict)


def _cmd_adapter(args) -> int:
    from .adapter import run_adapter

    argv = ["--harness", args.harness]
    if args.mappings:
        argv += ["--mappings", args.mappings]
    if args.repo:
        argv += ["--repo", args.repo]
    if args.timeout is not None:
        argv += ["--timeout", str(args.timeout)]
    if args.fail_open:
        argv += ["--fail-open"]
    for trust_dir_path in args.trust_dir:
        argv += ["--trust-dir", trust_dir_path]
    argv += ["--", *args.script]
    return int(run_adapter(argv) or 0)


def _cmd_validate(args) -> int:
    from .validate import validate_mapping

    errors = validate_mapping(args.file)
    if errors:
        for e in (errors if isinstance(errors, (list, tuple)) else [errors]):
            print(f"error: {e}", file=sys.stderr)
        return 1
    print(f"{args.file}: ok")
    return 0


def _cmd_scenarios(args) -> int:
    from .scenarios import run_scenarios

    lines, code = run_scenarios(args.repo, args.harness)
    print("\n".join(lines))
    return code


def _cmd_conformance(args) -> int:
    from .conformance import run_fixtures

    passed, failures = run_fixtures(args.harness)
    for failure in failures:
        print(f"FAIL: {failure}", file=sys.stderr)
    print(f"{passed} passed, {len(failures)} failed")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["adapter"]:
        # The adapter parses its own arguments: a usage error must land in the visible
        # NOT-checked path, and argparse's exit 2 reads as a deny on some harnesses.
        from .adapter import run_adapter

        return int(run_adapter(argv[1:]) or 0)
    if argv[:1] == ["record-skill-load"]:
        # parsed by the recorder itself: a usage error must not block the harness
        from .skill_load import run as record_skill_load

        return record_skill_load(argv[1:])
    try:
        args = _parser().parse_args(argv)
    except SystemExit as e:
        # `discover log` must never block the harness, even on a bad command line
        if argv[:2] == ["discover", "log"]:
            return 0
        raise
    if args.cmd == "manage":
        handler = {"generate": _cmd_generate, "check": _cmd_check, "validate": _cmd_validate,
                   "conformance": _cmd_conformance, "adopt": _cmd_adopt,
                   "scenarios": _cmd_scenarios}[args.mcmd]
    else:
        handler = {
            "adapter": _cmd_adapter, "discover": _cmd_discover, "capture": _cmd_capture,
            "inventory": _cmd_inventory, "env": _cmd_env, "equip": _cmd_equip,
        }[args.cmd]
    try:
        return handler(args)
    except Exception as e:  # visible, non-zero, never silent
        if e.__class__.__module__.startswith("polymorph") or isinstance(e, (ValueError, OSError)):
            print(f"polymorph: error: {e}", file=sys.stderr)
            return 2
        raise
