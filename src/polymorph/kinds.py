"""The kinds of agent configuration a repository provides, listed once.

Each kind has a treatment (docs/vocabulary.md):

- transliterate: read into the canonical config and written per harness through a
  mapping (settings, hooks; reader_claude.py and generate.py);
- link: discovered, reported in the gap report, and symlinked where a built-in
  coverage table says a harness reads it (skills, memory files, rules);
- report: discovered and reported only (the .claude/ directory).

inventory.py, adopt.py, reader_claude.py and equip.py read their paths from here.
This is code, not data: adding a kind changes what polymorph reads and moves in a
repository, which is a trust decision (docs/SPEC.md, "Trust").
"""
from __future__ import annotations

from dataclasses import dataclass

TRANSLITERATE = "transliterate"
LINK = "link"
REPORT = "report"
TREATMENTS = (TRANSLITERATE, LINK, REPORT)

FILE = "file"   # the source path is the item
DIR = "dir"     # each entry inside the source directory is an item


@dataclass(frozen=True)
class Source:
    """One place in a repository where a kind lives.

    path: repo-relative, forward slashes. shape: FILE or DIR.
    store: where `manage adopt` moves it inside the basecamp store, or None when
    adopt leaves it where the harness reads it (settings, hooks, .claude/). Skills
    are None too: which skills a repo has, and where they come from, belongs to the
    repo or to a skills tool such as helen, whose links a move would break.
    """

    path: str
    shape: str
    store: str | None = None


@dataclass(frozen=True)
class Kind:
    name: str
    treatment: str
    sources: tuple[Source, ...]


# The order is the gap report's order for the discover-and-report kinds.
KINDS: tuple[Kind, ...] = (
    Kind("settings", TRANSLITERATE, (Source(".agents/settings.json", FILE),)),
    Kind("hooks", TRANSLITERATE, (Source(".agents/hooks", DIR),)),
    Kind("skills", LINK, (Source(".agents/skills", DIR),)),   # not stored: see Source
    Kind("rules", LINK, (Source(".claude/rules", DIR, store="rules/claude"),
                         Source(".agents/rules", DIR, store="rules/agents"))),
    Kind("memory", LINK, (Source("AGENTS.md", FILE, store="AGENTS.md"),
                          Source("CLAUDE.md", FILE, store="CLAUDE.md"))),
    Kind("claude_dir", REPORT, (Source(".claude", DIR),)),
)

# The kinds the inventory discovers and the gap report covers: every kind not transliterated.
DISCOVER_AND_REPORT: tuple[str, ...] = tuple(kind.name for kind in KINDS if kind.treatment != TRANSLITERATE)


def kind_named(name: str) -> Kind:
    for kind in KINDS:
        if kind.name == name:
            return kind
    raise KeyError(name)


def only_source(name: str) -> str:
    """The path of a kind that has exactly one source (settings, hooks, skills, .claude/)."""
    (source,) = kind_named(name).sources
    return source.path


def adoptable() -> tuple[tuple[str, Source], ...]:
    """(kind name, source) for every source `manage adopt` moves into the store.

    Files before directories, each group in KINDS order: memory files are moved
    first, then rules.
    """
    with_store = [(kind.name, source) for kind in KINDS for source in kind.sources if source.store is not None]
    return tuple(sorted(with_store, key=lambda pair: pair[1].shape != FILE))
