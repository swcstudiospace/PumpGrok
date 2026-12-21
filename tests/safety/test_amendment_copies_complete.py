"""Closed-world guard: every quoting site of the 2026-11-17 amendment (OD-01).

Plan 18-07 sections 1-6 enumerate the source files that may carry the amended
finals. `prompts-assembled/*.xml` are additionally enumerated: they are
generated from `prompts/` (same generator family as `agents/*.md`) and
`assemble-prompts.sh --check`, which runs inside `make check`, requires them
in sync with the updated `core-directives.xml`, so the branch regenerates them
rather than leaving `make check` red. The `.agents/` tree is enumerated the
same way: it is generated from `agents/*.md` and `skills/` by
`scripts/generate-dot-adapter.py` (the DotAgents adapter, phase 20), so its
copies are listed alongside the sources they are generated from.
Grandfathered pre-amendment prose the
plan leaves in place is documented where it is excluded:
- skills/desk-operating-model/SKILL.md:25 keeps the old veto sentence
  (plan 18-07 section 3 scopes the skill change to L24 only);
- docs/RISK_POLICY.md row 9 keeps the old clause-9 quote (plan 18-07
  section 4 scopes the policy change to rows 1-4 and 8);
- AGENTS.md:5 keeps the old intro sentence (plan 18-07 section 4 scopes
  the AGENTS.md change to the Core Value line and the clause-1 bullet).
"""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ORACLE = REPO_ROOT / "tests" / "safety" / "amendment_2026_10_28_frozen.txt"

SEAT_FILES = tuple(
    f"agents/{seat}.md"
    for seat in (
        "chief",
        "exit",
        "journal",
        "risk",
        "rug",
        "scout",
        "shill",
        "signal",
        "sniper",
        "whale",
    )
)

ASSEMBLED_FILES = tuple(
    f"prompts-assembled/{seat}.xml"
    for seat in (
        "CHIEF",
        "EXIT",
        "JOURNAL",
        "RISK",
        "RUG",
        "SCOUT",
        "SHILL",
        "SIGNAL",
        "SNIPER",
        "WHALE",
    )
)

DOTAGENTS_SEAT_FILES = tuple(
    f".agents/agents/{seat}/agent.md"
    for seat in (
        "chief",
        "exit",
        "journal",
        "risk",
        "rug",
        "scout",
        "shill",
        "signal",
        "sniper",
        "whale",
    )
)

DOTAGENTS_OPERATING_MODEL = ".agents/skills/desk-operating-model/skill.md"

# marker -> files allowed to contain it, as repo-relative posix paths.
MARKERS: dict[str, frozenset[str]] = {
    "A live send happens only inside an arm record": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "skills/desk-operating-model/SKILL.md",
            "docs/RISK_POLICY.md",
            "prompts/_shared/core-directives.xml",
            *SEAT_FILES,
            *ASSEMBLED_FILES,
            *DOTAGENTS_SEAT_FILES,
            DOTAGENTS_OPERATING_MODEL,
            "tests/safety/amendment_2026_10_28_frozen.txt",
        }
    ),
    "The desk-signer process holds one signing key": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "rules/README.md",
            "docs/RISK_POLICY.md",
            "AGENTS.md",
            "tests/safety/amendment_2026_10_28_frozen.txt",
        }
    ),
    "desk-signer process alone holds one signing key, placed by the human outside git": frozenset(
        {
            "prompts/_shared/core-directives.xml",
            *SEAT_FILES,
            *ASSEMBLED_FILES,
            *DOTAGENTS_SEAT_FILES,
            ".planning/PROJECT.md",
            "tests/safety/amendment_2026_10_28_frozen.txt",
        }
    ),
    "A KILL ends new entries on that token path": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "docs/RISK_POLICY.md",
            "prompts/_shared/core-directives.xml",
            *SEAT_FILES,
            *ASSEMBLED_FILES,
            *DOTAGENTS_SEAT_FILES,
            "tests/safety/amendment_2026_10_28_frozen.txt",
        }
    ),
    "which continue under clauses 2 and 8": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "docs/RISK_POLICY.md",
            "tests/safety/amendment_2026_10_28_frozen.txt",
        }
    ),
    "are governed by clauses 2 and 8": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "docs/RISK_POLICY.md",
            "prompts/_shared/core-directives.xml",
            *SEAT_FILES,
            *ASSEMBLED_FILES,
            *DOTAGENTS_SEAT_FILES,
            "tests/safety/amendment_2026_10_28_frozen.txt",
        }
    ),
    "is never stored, and never authorises a send": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "docs/RISK_POLICY.md",
            "tests/safety/amendment_2026_10_28_frozen.txt",
        }
    ),
    "only inside an arm record a human created (constitution clause 2)": frozenset(
        {
            ".planning/PROJECT.md",
            "AGENTS.md",
            "tests/safety/amendment_2026_10_28_frozen.txt",
        }
    ),
    "v4 ships the path dormant": frozenset(
        {
            ".planning/PROJECT.md",
            "CLAUDE.md",
            "tests/safety/amendment_2026_10_28_frozen.txt",
        }
    ),
    "no arm record widens them": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "tests/safety/amendment_2026_10_28_frozen.txt",
        }
    ),
    "Live entries run only inside an arm record under clause 2": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "docs/RISK_POLICY.md",
            "tests/safety/amendment_2026_10_28_frozen.txt",
        }
    ),
    "SNIPER (buys) and EXIT (sells) remain the only seats that request sends": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "tests/safety/amendment_2026_10_28_frozen.txt",
        }
    ),
    "No return claims and no derived live status as authority": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "docs/RISK_POLICY.md",
            ".planning/amendment-decisions-2026-11-17.md",
            "tests/safety/amendment_2026_10_28_frozen.txt",
        }
    ),
    "the desk-signer process sends only after RISK clearance": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "tests/safety/amendment_2026_10_28_frozen.txt",
        }
    ),
    "Each send is recorded as SIGNED before its RPC call": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "docs/RISK_POLICY.md",
            "tests/safety/amendment_2026_10_28_frozen.txt",
        }
    ),
    "a notional cap in SOL no higher than 1.0": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "skills/desk-operating-model/SKILL.md",
            DOTAGENTS_OPERATING_MODEL,
            "docs/RISK_POLICY.md",
            "tests/safety/amendment_2026_10_28_frozen.txt",
        }
    ),
    "expiry no more than 168 hours after creation": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "skills/desk-operating-model/SKILL.md",
            DOTAGENTS_OPERATING_MODEL,
            "docs/RISK_POLICY.md",
            "tests/safety/amendment_2026_10_28_frozen.txt",
        }
    ),
    "bound to (strategy id, parameter-set hash) pairs": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "skills/desk-operating-model/SKILL.md",
            DOTAGENTS_OPERATING_MODEL,
            "docs/RISK_POLICY.md",
            "tests/safety/amendment_2026_10_28_frozen.txt",
        }
    ),
}

# stale marker -> files that must not contain it. Three grandfathered copies
# (module docstring) are excluded from exactly one file each.
STALE: dict[str, frozenset[str]] = {
    "A KILL ends that token path permanently": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "docs/RISK_POLICY.md",
            "prompts/_shared/core-directives.xml",
            *SEAT_FILES,
            *ASSEMBLED_FILES,
        }
    ),
    "Never set `mode: live`. Never put keys": frozenset({"rules/pumpgrok-team.mdc"}),
    "No code path can move real funds": frozenset({".planning/PROJECT.md"}),
    "A send requires the user's exact approval message": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "skills/desk-operating-model/SKILL.md",
            "docs/RISK_POLICY.md",
            "prompts/_shared/core-directives.xml",
            *SEAT_FILES,
        }
    ),
    "wait for a fresh human approval": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "docs/RISK_POLICY.md",
        }
    ),
    "for every spend until the human writes a higher autonomy level in the journal": frozenset(
        {
            "skills/desk-operating-model/SKILL.md",
            "prompts/_shared/core-directives.xml",
            *SEAT_FILES,
            *ASSEMBLED_FILES,
        }
    ),
    "for every live spend. Simulated paper fills": frozenset(
        {
            "prompts/_shared/core-directives.xml",
            "agents/risk.md",
            "prompts-assembled/RISK.xml",
        }
    ),
    "exact human approval by ticket ID": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "prompts/_shared/core-directives.xml",
            *SEAT_FILES,
            *ASSEMBLED_FILES,
        }
    ),
    "Live entries and exits run only on approved tickets": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "docs/RISK_POLICY.md",
        }
    ),
    "no agent and no desk process can move real funds": frozenset(
        {
            ".planning/PROJECT.md",
        }
    ),
    "No private keys, seed phrases or keypairs ever enter the system": frozenset(
        {
            ".planning/PROJECT.md",
            "AGENTS.md",
        }
    ),
    "No private keys or seed phrases ever enter the system": frozenset(
        {
            "rules/README.md",
        }
    ),
    "Live trading is never enabled by v4.": frozenset(
        {
            ".planning/PROJECT.md",
        }
    ),
    "Live trading is fail-closed: this release runs paper only": frozenset(
        {
            "CLAUDE.md",
        }
    ),
    "There is no live-capital level in these instructions.": frozenset(
        {
            "rules/pumpgrok-team.mdc",
        }
    ),
    "Only a dedicated throwaway wallet <=": frozenset(
        {
            "rules/pumpgrok-team.mdc",
            "docs/RISK_POLICY.md",
            "AGENTS.md",
        }
    ),
}

SKIP_DIRS = {".git", "__pycache__", "node_modules", "var", ".venv", ".receipts"}


def _text_files() -> list[Path]:
    out: list[Path] = []
    for path in sorted(REPO_ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(REPO_ROOT)
        if rel.parts[0] in SKIP_DIRS:
            continue
        if path.suffix in {".png", ".pyc", ".sqlite", ".sqlite-wal", ".sqlite-shm"}:
            continue
        out.append(path)
    return out


def test_no_unlisted_copy_of_any_final() -> None:
    files = _text_files()
    texts = {p: p.read_text(encoding="utf-8", errors="ignore") for p in files}
    for marker, allowed in MARKERS.items():
        hits = frozenset(
            p.relative_to(REPO_ROOT).as_posix() for p, text in texts.items() if marker in text
        ) - {"tests/safety/test_amendment_copies_complete.py"}
        unlisted = hits - allowed
        assert not unlisted, f"unlisted copy of {marker!r}: {sorted(unlisted)}"
        missing = allowed - hits - {"tests/safety/amendment_2026_10_28_frozen.txt"}
        assert not missing, f"listed copy drifted for {marker!r}: {sorted(missing)}"


def test_no_stale_wording_in_copy_files() -> None:
    for marker, scoped in STALE.items():
        for rel in sorted(scoped):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            assert marker not in text, f"{rel} still carries: {marker!r}"


def test_frozen_oracle_covers_every_marker() -> None:
    oracle = ORACLE.read_text(encoding="utf-8")
    for marker in MARKERS:
        assert marker in oracle, f"oracle missing {marker!r}"
