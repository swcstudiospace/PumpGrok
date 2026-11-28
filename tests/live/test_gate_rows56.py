"""Gate rows 5 and 6 follow the wallet and live settings (LIV-03, criterion 5).

Rows read the wallet allowlist and ``live.notional_cap_lamports`` from the
passed settings object; empty allowlist, unset cap and out-of-range cap stay
fail-closed with the existing reasons. Out-of-range caps cannot be built
through validated settings, so those two cases use an unvalidated double to
prove the row itself refuses them.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from pumpgrok.config.settings import Settings
from pumpgrok.core.units import LAMPORTS_PER_SOL
from pumpgrok.execution.live.live_gate import LiveGate

NOW = "2026-10-20T00:00:00Z"
# RFC 8032 TEST 1 public key in base58; a real (non-small-order) Ed25519 point.
VALID_KEY = "FVen3X669xLzsi6N2V91DoiyzHzg1uAgqiT8jZ9nS96Z"
ALLOWLIST_EMPTY = "wallet.allowlist is empty; no public key is allowlisted"
CAP_UNSET = "live.notional_cap_lamports is not set"
CAP_RANGE = "live.notional_cap_lamports must satisfy 0 < value <= 1 SOL"


def _settings(*, allowlist: tuple[str, ...] = (), cap: int | None = LAMPORTS_PER_SOL) -> Settings:
    return Settings(
        # Live mode keeps the wallet input; paper drops it before decode.
        mode="live",
        wallet={"allowlist": list(allowlist)},
        live={"notional_cap_lamports": cap},
    )


def _by_id(gate: LiveGate) -> dict:
    return {item.id: item for item in gate.evaluate(now=NOW)}


def _gate(tmp_path: Path, settings: Settings) -> dict:
    return _by_id(LiveGate(mode="live", environ={}, root=tmp_path, settings=settings))


def test_allowlist_with_one_key_meets_row_5(tmp_path: Path) -> None:
    gate = _gate(tmp_path, _settings(allowlist=(VALID_KEY,)))
    assert gate["wallet_allowlist"].met is True
    assert gate["wallet_allowlist"].reason == "wallet.allowlist lists 1 public key(s)"


def test_empty_allowlist_unmets_row_5(tmp_path: Path) -> None:
    gate = _gate(tmp_path, _settings())
    assert gate["wallet_allowlist"].met is False
    assert gate["wallet_allowlist"].reason == ALLOWLIST_EMPTY


def test_cap_of_one_sol_meets_row_6(tmp_path: Path) -> None:
    gate = _gate(tmp_path, _settings(cap=LAMPORTS_PER_SOL))
    assert gate["notional_cap"].met is True


def test_unset_cap_unmets_row_6(tmp_path: Path) -> None:
    gate = _gate(tmp_path, _settings(cap=None))
    assert gate["notional_cap"].met is False
    assert gate["notional_cap"].reason == CAP_UNSET


def test_zero_cap_unmets_row_6(tmp_path: Path) -> None:
    """A zero cap refuses at the row even when settings validation is bypassed."""
    double = SimpleNamespace(
        wallet=SimpleNamespace(allowlist=()),
        live=SimpleNamespace(notional_cap_lamports=0),
    )
    gate = _by_id(LiveGate(mode="live", environ={}, root=tmp_path, settings=double))
    assert gate["notional_cap"].met is False
    assert gate["notional_cap"].reason == CAP_RANGE


def test_above_ceiling_cap_unmets_row_6(tmp_path: Path) -> None:
    """A cap above 1 SOL refuses at the row even when settings validation is bypassed."""
    double = SimpleNamespace(
        wallet=SimpleNamespace(allowlist=()),
        live=SimpleNamespace(notional_cap_lamports=LAMPORTS_PER_SOL + 1),
    )
    gate = _by_id(LiveGate(mode="live", environ={}, root=tmp_path, settings=double))
    assert gate["notional_cap"].met is False
    assert gate["notional_cap"].reason == CAP_RANGE


def test_rows_follow_settings_changes(tmp_path: Path) -> None:
    """Swapping the settings object flips rows 5 and 6; settings win over kwargs."""
    before = _gate(tmp_path, _settings())
    assert before["wallet_allowlist"].met is False
    assert before["notional_cap"].met is True
    after = _gate(tmp_path, _settings(allowlist=(VALID_KEY,), cap=None))
    assert after["wallet_allowlist"].met is True
    assert after["notional_cap"].met is False
    kwargs_gate = _by_id(
        LiveGate(
            mode="live",
            environ={},
            root=tmp_path,
            wallet_allowlist=(VALID_KEY,),
            notional_cap_lamports=None,
            settings=_settings(),
        )
    )
    assert kwargs_gate["wallet_allowlist"].met is False
    assert kwargs_gate["notional_cap"].met is True
