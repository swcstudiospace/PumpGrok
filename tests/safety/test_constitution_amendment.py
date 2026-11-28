"""Amendment oracle: unchanged 2026-10-25 guards still match the 2026-11-17 frozen text.

Pins what the 2026-11-17 amendment (OD-01) did not change: the ten-role
correction, the BLIND guards (skill lines 31-32, core clause 10, RISK_POLICY
section 2.4, PROJECT.md BLIND constraint and strategy row), and the clause 10
exception in every seat file. The amended clause-2/8 assertions live in
test_constitution_amendment_2026_10_28.py. Clause 10 wording is authoritative in
.planning/AMENDMENT-2026-10-25.md; the carriers and the frozen copy must match it.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FROZEN = REPO_ROOT / "tests" / "safety" / "amendment_2026_10_28_frozen.txt"
RULES = REPO_ROOT / "rules" / "pumpgrok-team.mdc"
SKILL = REPO_ROOT / "skills" / "desk-operating-model" / "SKILL.md"
CORE = REPO_ROOT / "prompts" / "_shared" / "core-directives.xml"
RISK_AGENT = REPO_ROOT / "agents" / "risk.md"
RISK_POLICY = REPO_ROOT / "docs" / "RISK_POLICY.md"
PROJECT = REPO_ROOT / ".planning" / "PROJECT.md"
AMENDMENT = REPO_ROOT / ".planning" / "AMENDMENT-2026-10-25.md"
SEATS = ("chief", "exit", "journal", "risk", "rug", "scout", "shill", "signal", "sniper", "whale")
EXPECTED_SECTIONS = (
    "rules-line-8-roles",
    "rules-signal-bullet",
    "rules-journal-bullet",
    "skill-l31",
    "skill-l32-roles",
    "core-clause-10",
    "core-clause-10-exception",
    "risk-policy-2.4-heading",
    "risk-policy-2.4-paragraph",
    "project-blind-constraint",
    "project-strategy-row",
)

def _load_frozen() -> dict[str, str]:
    sections: dict[str, str] = {}
    current: str | None = None
    buf: list[str] = []

    def flush() -> None:
        if current is not None:
            sections[current] = "\n".join(buf)

    for raw in FROZEN.read_text(encoding="utf-8").splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            flush()
            current = None
            buf = []
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            flush()
            current = stripped[1:-1]
            buf = []
            continue
        if current is None:
            raise AssertionError(f"frozen oracle content outside section: {raw!r}")
        buf.append(raw)
    flush()
    return sections


def _frozen() -> dict[str, str]:
    sections = _load_frozen()
    missing = [name for name in EXPECTED_SECTIONS if name not in sections]
    assert not missing, f"frozen oracle missing sections: {missing}"
    return sections


def _rule_clause(prefix: str) -> str:
    for line in RULES.read_text(encoding="utf-8").splitlines():
        if line.startswith(prefix):
            return line
    raise AssertionError(f"rules file has no line starting with {prefix!r}")


def _amendment_clause_10() -> str:
    matches = [
        line.removeprefix("    ")
        for line in AMENDMENT.read_text(encoding="utf-8").splitlines()
        if line.startswith("    10. If you cannot obtain live data")
    ]
    assert len(matches) == 1, matches
    return matches[0]


def test_frozen_oracle_guards_stay_consistent() -> None:
    sections = _frozen()
    assert sections["core-clause-10-exception"] in sections["core-clause-10"]


def test_rules_ten_role_correction_matches_frozen() -> None:
    sections = _frozen()
    assert _rule_clause("Use the ten definitions") == sections["rules-line-8-roles"]
    text = RULES.read_text(encoding="utf-8")
    assert sections["rules-signal-bullet"] in text
    assert sections["rules-journal-bullet"] in text


def test_skill_constitution_copies_match_frozen() -> None:
    sections = _frozen()
    lines = SKILL.read_text(encoding="utf-8").splitlines()
    assert sections["skill-l31"] in lines, "SKILL.md L31 wording drifted"
    assert sections["skill-l32-roles"] in lines, "SKILL.md L32 roles drifted"


def _core_section_text(section_id: str) -> str:
    root = ET.parse(CORE).getroot()
    for section in root.findall("section"):
        if section.get("id") == section_id:
            return section.text or ""
    raise AssertionError(f"core-directives.xml has no section {section_id!r}")


def test_core_clause_10_matches_amendment() -> None:
    sections = _frozen()
    for section_id in ("security-constitution", "security-constitution-risk"):
        matches = [
            line
            for line in _core_section_text(section_id).splitlines()
            if line.startswith("10. If you cannot obtain live data")
        ]
        assert len(matches) == 1, (section_id, matches)
        assert matches[0] == _amendment_clause_10(), section_id
    assert sections["core-clause-10"] == _amendment_clause_10()


def test_clause_10_exception_in_every_seat_file() -> None:
    clause = _amendment_clause_10()
    start = clause.index("Exception while")
    exception = clause[start:]
    for seat in SEATS:
        text = (REPO_ROOT / "agents" / f"{seat}.md").read_text(encoding="utf-8")
        assert exception in text, f"agents/{seat}.md lost the clause 10 exception"
    risk_lines = [
        line
        for line in RISK_AGENT.read_text(encoding="utf-8").splitlines()
        if line.startswith("10. If you cannot obtain live data")
    ]
    assert len(risk_lines) == 1, risk_lines
    assert risk_lines[0] == clause


def test_risk_policy_section_24_matches_frozen() -> None:
    sections = _frozen()
    lines = RISK_POLICY.read_text(encoding="utf-8").splitlines()
    assert sections["risk-policy-2.4-heading"] in lines
    assert sections["risk-policy-2.4-paragraph"] in lines


def test_project_blind_constraint_and_strategy_row_match_frozen() -> None:
    sections = _frozen()
    lines = PROJECT.read_text(encoding="utf-8").splitlines()
    assert any(sections["project-blind-constraint"] in line for line in lines), (
        "PROJECT.md BLIND constraint drifted"
    )
    assert f"- {sections['project-strategy-row']}" in lines


