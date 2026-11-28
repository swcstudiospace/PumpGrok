"""Event-source literal-sites pin (LIV-20).

Derived by AST walk over src/**/*.py on 2026-11-28 (nine Literal sites, plus
two non-annotation duplicates below). No target module is imported: only
``ast`` parsing, so the pin cannot be fooled by runtime aliasing.

Inventory (values shown post-change; owners per ownership.yaml, last match wins):

Literal[...] annotation sites (exactly nine):
- src/pumpgrok/ledger/events.py:31
  canonical EventSource, bot-02-risk (ledger/**) -> WIDENED {"paper","replay","manual","live"}
- src/pumpgrok/execution/__init__.py:43
  bot-04-sniper (execution/**) -> NARROW (pinned)
- src/pumpgrok/execution/paper_factory.py:129 and :170
  bot-04-sniper (execution/**) -> NARROW (pinned, two sites one file)
- src/pumpgrok/execution/paper_adapter/adapter.py:60
  bot-04-sniper (execution/**) -> NARROW (pinned)
- src/pumpgrok/execution/paper_adapter/buy.py:41
  bot-04-sniper (execution/**) -> NARROW (pinned)
- src/pumpgrok/execution/paper_adapter/marks.py:63
  bot-04-sniper (execution/**) -> NARROW (pinned)
- src/pumpgrok/tools/portfolio/ledger_read.py:30
  bot-09-journal (tools/portfolio/**) -> NARROW (pinned)
- src/pumpgrok/tools/portfolio/ledger_write.py:38
  bot-09-journal (tools/portfolio/**) -> NARROW (pinned)

Non-annotation duplicates, both bot-02-risk, both pinned NARROW (this plan may
only write ledger/events.py, so they stay narrow; widening them is a later
plan's job and must update this pin):
- src/pumpgrok/ledger/store.py:31 SOURCES frozenset (store refuses "live" rows)
- src/pumpgrok/risk/engine/steps.py:238 membership-tuple fallback to "paper"

Scope is src/ only: test files assert vocabulary strings as expectations and
must not count as sites. Changing any site's literal set, or adding/removing a
site, fails this test. If unrelated edits shift line numbers, re-derive with an
AST walk and update the expected maps below.
"""

from __future__ import annotations

import ast
from pathlib import Path

SRC_ROOT = Path(__file__).resolve().parents[2] / "src"
NARROW = ("manual", "paper", "replay")
WIDENED = ("live", "manual", "paper", "replay")
VOCABULARIES = (NARROW, WIDENED)

EXPECTED_LITERAL_SITES: dict[str, list[tuple[int, tuple[str, ...]]]] = {
    "pumpgrok/ledger/events.py": [(31, WIDENED)],
    "pumpgrok/execution/__init__.py": [(43, NARROW)],
    "pumpgrok/execution/paper_factory.py": [(129, NARROW), (170, NARROW)],
    "pumpgrok/execution/paper_adapter/adapter.py": [(60, NARROW)],
    "pumpgrok/execution/paper_adapter/buy.py": [(41, NARROW)],
    "pumpgrok/execution/paper_adapter/marks.py": [(63, NARROW)],
    "pumpgrok/tools/portfolio/ledger_read.py": [(30, NARROW)],
    "pumpgrok/tools/portfolio/ledger_write.py": [(38, NARROW)],
}

EXPECTED_BARE_SITES: dict[str, list[tuple[int, tuple[str, ...]]]] = {
    "pumpgrok/ledger/store.py": [(31, NARROW)],
    "pumpgrok/risk/engine/steps.py": [(238, NARROW)],
}


def _is_literal(func: ast.AST) -> bool:
    return (isinstance(func, ast.Name) and func.id == "Literal") or (
        isinstance(func, ast.Attribute) and func.attr == "Literal"
    )


def _vocabulary_values(node: ast.AST) -> tuple[str, ...] | None:
    if (
        isinstance(node, (ast.List, ast.Set, ast.Tuple))
        and node.elts
        and all(
            isinstance(e, ast.Constant) and isinstance(e.value, str)
            for e in node.elts
        )
    ):
        values = tuple(sorted(e.value for e in node.elts))
        if values in VOCABULARIES:
            return values
    return None


SiteMap = dict[str, list[tuple[int, tuple[str, ...]]]]


def _record(
    found: SiteMap, rel: str, lineno: int, values: tuple[str, ...]
) -> None:
    found.setdefault(rel, []).append((lineno, values))


def _walk_literal(
    node: ast.Subscript, rel: str, literal: SiteMap, bare: SiteMap
) -> None:
    values = _vocabulary_values(node.slice)
    if values is not None:
        _record(literal, rel, node.lineno, values)
    for child in ast.iter_child_nodes(node):
        if child is node.slice:
            continue
        _walk(child, rel, literal, bare)


def _walk(node: ast.AST, rel: str, literal: SiteMap, bare: SiteMap) -> None:
    if isinstance(node, ast.Subscript) and _is_literal(node.value):
        _walk_literal(node, rel, literal, bare)
        return
    values = _vocabulary_values(node)
    if values is not None:
        _record(bare, rel, node.lineno, values)
        return
    for child in ast.iter_child_nodes(node):
        _walk(child, rel, literal, bare)


def _read_tree(path: Path, rel_parts: str) -> ast.Module:
    try:
        return ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError) as exc:
        raise AssertionError(
            f"event-source pin cannot read {rel_parts}: {exc}"
        ) from exc


def _collect() -> tuple[SiteMap, SiteMap]:
    literal: SiteMap = {}
    bare: SiteMap = {}
    for path in sorted(SRC_ROOT.rglob("*.py")):
        rel_parts = path.relative_to(SRC_ROOT).as_posix()
        if any(part.startswith(".") for part in path.relative_to(SRC_ROOT).parts):
            continue
        if ".venv" in path.parts or "site-packages" in path.parts:
            continue
        _walk(_read_tree(path, rel_parts), rel_parts, literal, bare)
    for found in (literal, bare):
        for sites in found.values():
            sites.sort()
    return literal, bare


def test_literal_annotation_sites_are_exactly_nine() -> None:
    literal, _ = _collect()
    total = sum(len(sites) for sites in literal.values())
    assert total == 9, f"expected exactly nine Literal event-source sites, found {total}: {literal}"
    assert literal == EXPECTED_LITERAL_SITES


def test_risk_owned_duplicates_stay_narrow() -> None:
    _, bare = _collect()
    assert bare == EXPECTED_BARE_SITES
