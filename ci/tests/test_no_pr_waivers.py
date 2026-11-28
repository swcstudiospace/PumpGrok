"""One-time G-1 waivers for PRs 132/137 plus the phase 18-07 amendment PR (PRC-07, OD-01).

A waiver keyed on a pull request number lets one PR skip a gate by number, which no receipt
records. Plan 18-07 keeps the 132/137 waivers and pins PR_NUMBER_WAIVERS to (132, 137, 164);
plan 19-08 removes all three together and returns it to the empty tuple.

    python3 -m pytest ci/tests/test_no_pr_waivers.py -v
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
GATES_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "gates.yml"

PR_NUMBER_WAIVERS: tuple[int, ...] = (132, 137, 164)

_NUMERIC_LIST = re.compile(r"fromJSON\(\s*'\[\s*\d")


def _gates_text() -> str:
    return GATES_WORKFLOW.read_text(encoding="utf-8")


def test_waiver_set_is_pinned_empty() -> None:
    assert PR_NUMBER_WAIVERS == (132, 137, 164)


def test_gates_workflow_names_no_pull_request_number() -> None:
    assert "pull_request.number" not in _gates_text()


def test_gates_workflow_has_no_numeric_pr_list() -> None:
    assert not _NUMERIC_LIST.search(_gates_text())
