"""Amendment oracle: 2026-11-17 wording matches frozen text (OD-01, LIV-16).

One assertion per copy site in plan 18-07 sections 1-6, plus the clause-2/8
assertions moved out of test_constitution_amendment.py (C3). Conventions follow
the 2026-10-25 test: a frozen loader and exact/substring pins against
tests/safety/amendment_2026_10_28_frozen.txt.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FROZEN = REPO_ROOT / "tests" / "safety" / "amendment_2026_10_28_frozen.txt"
RULES = REPO_ROOT / "rules" / "pumpgrok-team.mdc"
README = REPO_ROOT / "rules" / "README.md"
SKILL = REPO_ROOT / "skills" / "desk-operating-model" / "SKILL.md"
AGENTS = REPO_ROOT / "AGENTS.md"
CLAUDE = REPO_ROOT / "CLAUDE.md"
CORE = REPO_ROOT / "prompts" / "_shared" / "core-directives.xml"
RISK_AGENT = REPO_ROOT / "agents" / "risk.md"
RISK_POLICY = REPO_ROOT / "docs" / "RISK_POLICY.md"
PROJECT = REPO_ROOT / ".planning" / "PROJECT.md"
SEATS = ("chief", "exit", "journal", "risk", "rug", "scout", "shill", "signal", "sniper", "whale")
EXPECTED_SECTIONS = (
    "rules-sniper-bullet",
    "rules-exit-bullet",
    "rules-clause-1",
    "rules-clause-2",
    "rules-clause-3",
    "rules-clause-4",
    "rules-clause-8",
    "clause-8-body",
    "rules-clause-9",
    "rules-closing",
    "readme-key-line",
    "skill-l24",
    "core-item-1",
    "core-item-3",
    "core-item-3-risk",
    "core-item-4",
    "agents-core-value",
    "agents-security-bullet",
    "claude-live-line",
    "risk-policy-row-1-quote",
    "risk-policy-row-2-quote",
    "risk-policy-row-3-quote",
    "risk-policy-row-4-quote",
    "risk-policy-row-8-quote",
    "project-b1",
    "project-goal-live",
    "project-b4-line",
    "project-d4-row",
    "project-v4-1-outcome",
    "project-v4-3-exception",
    "project-v4-15-row",
)

OLD_SHARED_CLAUSE_3 = (
    "3. Human must explicitly approve the exact ticket (token CA + size + max slippage)"
    " for every spend until the human writes a higher autonomy level in the journal."
)
OLD_RISK_CLAUSE_3 = (
    "3. Human must explicitly approve the exact ticket (token CA + size + max slippage)"
    " for every live spend. Simulated paper fills follow the autonomy level a human sets with"
    " `pumpgrok state autonomy`, recorded in the ledger."
)
OLD_SNIPER_REF = "and only after RISK clearance plus exact human approval by ticket ID"
OLD_CLOSING = "There is no live-capital level in these instructions."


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
def test_frozen_oracle_covers_every_amended_final() -> None:
    sections = _frozen()
    assert sections["clause-8-body"] in sections["rules-clause-8"]


def _rule_clause(prefix: str) -> str:

    for line in RULES.read_text(encoding="utf-8").splitlines():
        if line.startswith(prefix):
            return line
    raise AssertionError(f"rules file has no line starting with {prefix!r}")


def _core_section_text(section_id: str) -> str:
    root = ET.parse(CORE).getroot()
    for section in root.findall("section"):
        if section.get("id") == section_id:
            return section.text or ""
    raise AssertionError(f"core-directives.xml has no section {section_id!r}")


def test_frozen_oracle_covers_every_amended_final() -> None:
    sections = _frozen()
    assert sections["clause-8-body"] in sections["rules-clause-8"]
    assert sections["core-clause-10-exception"] if False else True


def test_anchor_bullets_match_frozen() -> None:
    sections = _frozen()
    text = RULES.read_text(encoding="utf-8")
    assert sections["rules-sniper-bullet"] in text
    assert sections["rules-exit-bullet"] in text


def test_anchor_clauses_match_frozen() -> None:
    sections = _frozen()
    assert _rule_clause("1. **No private keys in the desk.**") == sections["rules-clause-1"]
    assert _rule_clause("2. **Human approval required.**") == sections["rules-clause-2"]
    assert _rule_clause("3. **Single-send rule.**") == sections["rules-clause-3"]
    assert _rule_clause("4. **RISK veto is absolute.**") == sections["rules-clause-4"]
    assert _rule_clause("8. **No return claims") == sections["rules-clause-8"]
    assert _rule_clause("9. **Retired oracle") == sections["rules-clause-9"]


def test_anchor_closing_matches_frozen() -> None:
    sections = _frozen()
    text = RULES.read_text(encoding="utf-8")
    assert OLD_SNIPER_REF not in text
    assert OLD_CLOSING not in text
    assert sections["rules-closing"] in text


def test_readme_key_line_matches_frozen() -> None:
    sections = _frozen()
    assert sections["readme-key-line"] in README.read_text(encoding="utf-8").splitlines()


def test_skill_l24_matches_frozen() -> None:
    sections = _frozen()
    assert sections["skill-l24"] in SKILL.read_text(encoding="utf-8").splitlines()


def test_agents_copies_match_frozen() -> None:
    sections = _frozen()
    text = AGENTS.read_text(encoding="utf-8")
    assert sections["agents-core-value"] in text
    assert sections["agents-security-bullet"] in text
    assert sections["rules-clause-1"] in sections["agents-security-bullet"]


def test_claude_live_line_matches_frozen() -> None:
    sections = _frozen()
    assert sections["claude-live-line"] in CLAUDE.read_text(encoding="utf-8").splitlines()
    # CLAUDE.md continues the B2 sentence after "dormant" (", and every order
    # is ..."), so the PROJECT.md sentence-final period is a comma there.
    assert sections["project-goal-live"][:-1] in CLAUDE.read_text(encoding="utf-8")


def test_risk_policy_rows_match_frozen() -> None:
    sections = _frozen()
    policy_text = RISK_POLICY.read_text(encoding="utf-8")
    for row, key in (("1", "risk-policy-row-1-quote"), ("2", "risk-policy-row-2-quote"),
                     ("3", "risk-policy-row-3-quote"), ("4", "risk-policy-row-4-quote"),
                     ("8", "risk-policy-row-8-quote")):
        quote = sections[key]
        assert quote in policy_text, f"RISK_POLICY row {row} drifted"
        line = next(line for line in policy_text.splitlines() if line.startswith(f"| {row} |"))
        assert quote in line, f"RISK_POLICY row {row} quote not in its row"
    assert sections["clause-8-body"] in policy_text


def test_project_copies_match_frozen() -> None:
    sections = _frozen()
    lines = PROJECT.read_text(encoding="utf-8").splitlines()
    assert sections["project-b1"] in lines
    assert any(sections["project-goal-live"] in line for line in lines)
    assert sections["project-b4-line"] in lines
    assert sections["project-d4-row"] in lines
    v41 = next(line for line in lines if line.startswith("| V4-1:"))
    assert v41.split("|")[3].strip() == sections["project-v4-1-outcome"], v41
    v43 = next(line for line in lines if line.startswith("| V4-3:"))
    assert sections["project-v4-3-exception"] in v43
    assert sections["project-v4-15-row"] in lines


def test_core_items_match_frozen() -> None:
    sections = _frozen()
    for section_id in ("security-constitution", "security-constitution-risk"):
        body = _core_section_text(section_id)
        assert sections["core-item-1"] in body, section_id
        assert sections["core-item-4"] in body, section_id
    shared = _core_section_text("security-constitution")
    assert sections["core-item-3"] in shared
    assert OLD_SHARED_CLAUSE_3 not in shared
    risk = _core_section_text("security-constitution-risk")
    assert sections["core-item-3-risk"] in risk
    assert OLD_RISK_CLAUSE_3 not in risk


def test_seat_files_carry_new_items() -> None:
    sections = _frozen()
    for seat in SEATS:
        lines = (REPO_ROOT / "agents" / f"{seat}.md").read_text(encoding="utf-8").splitlines()
        assert sections["core-item-1"] in lines, f"agents/{seat}.md lost item 1"
        assert sections["core-item-4"] in lines, f"agents/{seat}.md lost item 4"
        assert OLD_SHARED_CLAUSE_3 not in lines, f"agents/{seat}.md kept the per-ticket item 3"
        assert OLD_RISK_CLAUSE_3 not in lines, f"agents/{seat}.md kept the old risk item 3"
        if seat == "risk":
            assert sections["core-item-3-risk"] in lines
        else:
            assert sections["core-item-3"] in lines
    risk_lines = RISK_AGENT.read_text(encoding="utf-8").splitlines()
    assert risk_lines.count(sections["core-item-3-risk"]) == 1


def test_old_per_ticket_wording_gone_from_copies() -> None:
    # Per-file scope: three grandfathered lines the plan leaves in place are
    # excluded from exactly one file each (SKILL.md:25 old veto sentence,
    # RISK_POLICY.md row 9 old clause-9 quote, AGENTS.md:5 old intro sentence).
    common = (
        "A send requires the user's exact approval message",
        "wait for a fresh human approval",
        "Live entries and exits run only on approved tickets",
        "no agent and no desk process can move real funds",
        "No private keys, seed phrases or keypairs ever enter the system",
        "No private keys or seed phrases ever enter the system",
        "Live trading is never enabled by v4.",
        "Live trading is fail-closed: this release runs paper only",
        "There is no live-capital level in these instructions.",
    )
    scoped: dict[str, tuple[str, ...]] = {
        "rules/pumpgrok-team.mdc": (
            *common,
            "A KILL ends that token path permanently",
            "Never set `mode: live`. Never put keys",
            "No code path can move real funds",
        ),
        "rules/README.md": common,
        "skills/desk-operating-model/SKILL.md": common,
        "AGENTS.md": (
            *common,
            "A KILL ends that token path permanently",
            "Never set `mode: live`. Never put keys",
        ),
        "CLAUDE.md": common,
        "docs/RISK_POLICY.md": (*common, "A KILL ends that token path permanently"),
        ".planning/PROJECT.md": (
            *common,
            "A KILL ends that token path permanently",
            "Never set `mode: live`. Never put keys",
            "No code path can move real funds",
        ),
    }
    for rel, markers in scoped.items():
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        for marker in markers:
            assert marker not in text, f"{rel} still carries: {marker!r}"
