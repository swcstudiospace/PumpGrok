"""Wallet allowlist and notional cap feed live gate rows 5 and 6 (R21, fail closed).

Rows 5 and 6 read the allowlist and the cap the caller passes in; both default to
unmet. Row 8 is met only through the closed registry holding exactly ``signer``;
row 9 stays unmet with no ledger store configured.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pumpgrok.config.settings import WalletSettings
from pumpgrok.core.units import LAMPORTS_PER_SOL
from pumpgrok.execution.live.live_gate import PRECONDITION_IDS, LiveGate, Precondition

NOW = "2026-10-20T00:00:00Z"
# RFC 8032 TEST 1 public key in base58; a real (non-small-order) Ed25519 point.
VALID_KEY = "FVen3X669xLzsi6N2V91DoiyzHzg1uAgqiT8jZ9nS96Z"
ALLOWLIST_EMPTY = "wallet.allowlist is empty; no public key is allowlisted"
CAP_UNSET = "live.notional_cap_lamports is not set"
CAP_RANGE = "live.notional_cap_lamports must satisfy 0 < value <= 1 SOL"
ADAPTER_MET = "registered through the closed registry"
HALT_UNMET = "ledger unreadable: no ledger store configured"


def _by_id(gate: LiveGate) -> dict[str, Precondition]:
    return {item.id: item for item in gate.evaluate(now=NOW)}


def test_default_gate_refuses_entries_with_row_8_through_registry(tmp_path: Path) -> None:
    """Default settings: every row unmet except row 8, met through the registry."""
    rows = LiveGate(mode="live", environ={}, root=tmp_path).evaluate(now=NOW)
    assert tuple(item.id for item in rows) == PRECONDITION_IDS
    by_id = {item.id: item for item in rows}
    assert by_id["adapter_registered"].met is True
    assert ADAPTER_MET in by_id["adapter_registered"].reason
    for item in rows:
        if item.id != "adapter_registered":
            assert item.met is False, item.id
    assert by_id["wallet_allowlist"].reason == ALLOWLIST_EMPTY
    assert by_id["notional_cap"].reason == CAP_UNSET


def test_allowlist_of_one_key_meets_row_5_only(tmp_path: Path) -> None:
    """One 32-byte public key meets row 5; rows 1 to 4, 7, 8 and 9 do not change."""
    assert WalletSettings(allowlist=(VALID_KEY,)).allowlist == (VALID_KEY,)
    baseline = _by_id(LiveGate(mode="live", environ={}, root=tmp_path))
    gate = _by_id(
        LiveGate(
            mode="live",
            environ={},
            root=tmp_path,
            wallet_allowlist=(VALID_KEY,),
        )
    )
    assert gate["wallet_allowlist"].met is True
    assert gate["wallet_allowlist"].reason == "wallet.allowlist lists 1 public key(s)"
    assert gate["notional_cap"].met is False
    for name in (
        "mode_live",
        "live_enable_env",
        "min_paper_days",
        "performance_thresholds",
        "confirmation_record",
        "adapter_registered",
        "no_active_stop",
    ):
        assert gate[name] == baseline[name], name


def test_cap_of_one_sol_meets_row_6(tmp_path: Path) -> None:
    """A cap equal to LAMPORTS_PER_SOL is the ceiling and is accepted."""
    gate = _by_id(
        LiveGate(
            mode="live",
            environ={},
            root=tmp_path,
            notional_cap_lamports=LAMPORTS_PER_SOL,
        )
    )
    assert gate["notional_cap"].met is True
    assert gate["notional_cap"].reason == (
        f"live.notional_cap_lamports is {LAMPORTS_PER_SOL} (ceiling 1 SOL)"
    )
    assert gate["wallet_allowlist"].met is False


@pytest.mark.parametrize("cap", [0, LAMPORTS_PER_SOL + 1])
def test_out_of_range_cap_leaves_row_6_unmet(tmp_path: Path, cap: int) -> None:
    """Zero and anything above 1 SOL both report the range reason."""
    gate = _by_id(LiveGate(mode="live", environ={}, root=tmp_path, notional_cap_lamports=cap))
    assert gate["notional_cap"].met is False
    assert gate["notional_cap"].reason == CAP_RANGE


@pytest.mark.parametrize(
    ("allowlist", "cap"),
    [
        ((), None),
        ((VALID_KEY,), None),
        ((), LAMPORTS_PER_SOL),
        ((VALID_KEY,), LAMPORTS_PER_SOL),
        ((VALID_KEY,), 0),
    ],
)
def test_row_8_met_through_registry_row_9_stays_unmet(
    tmp_path: Path, allowlist: tuple[str, ...], cap: int | None
) -> None:
    """Row 8 holds through the closed registry; row 9 stays unmet with no store."""
    gate = _by_id(
        LiveGate(
            mode="live",
            environ={"PUMPGROK_LIVE_ENABLE": "1"},
            root=tmp_path,
            live_enabled=True,
            wallet_allowlist=allowlist,
            notional_cap_lamports=cap,
        )
    )
    assert gate["adapter_registered"].met is True
    assert ADAPTER_MET in gate["adapter_registered"].reason
    assert gate["no_active_stop"].met is False
    assert gate["no_active_stop"].reason == HALT_UNMET
