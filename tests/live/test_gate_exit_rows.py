"""RSK-09 exit carve-out, gate half (criterion 7): exits pass the entry-only stops.

Exit sells check only rows 1, 2, 5, 6, 8 (``EXIT_ROW_IDS``). A halt, a kill
latch, an open breaker, an expired arm, or no arm record ever refuses an exit,
while entries are refused in the very same states. The exit row membership is
pinned literally: adding or dropping a row breaks the test.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pumpgrok.core.units import LAMPORTS_PER_SOL
from pumpgrok.execution.live.live_gate import EXIT_ROW_IDS, PRECONDITION_IDS, LiveGate
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.risk.killswitch import killswitch_file

_TS = "2026-01-01T00:00:00Z"
_WALLET = "So11111111111111111111111111111111111111112"
_EXIT_NUMBERS = (1, 2, 5, 6, 8)


def _gate(
    root: Path,
    *,
    environ: dict[str, str] | None = None,
    ledger: LedgerStore | None = None,
    registry: Any | None = None,
) -> LiveGate:
    env = {"PUMPGROK_LIVE_ENABLE": "1"} if environ is None else dict(environ)
    return LiveGate(
        mode="live",
        environ=env,
        root=root,
        live_enabled=True,
        wallet_allowlist=(_WALLET,),
        notional_cap_lamports=LAMPORTS_PER_SOL,
        registry=registry,
        ledger=ledger,
    )


def _append(store: LedgerStore, type: str, payload: dict[str, Any], idem: str) -> None:
    store.append(
        ts_utc=_TS,
        source="paper",
        correlation_id=f"exit-rows-{idem}",
        idempotency_key=f"exit-rows|{idem}",
        type=type,
        payload=payload,
    )


def _halt_payload() -> dict[str, Any]:
    return {
        "source": "paper",
        "reason": "manual",
        "detail": "test halt",
        "equity_lamports": 1_000_000,
        "day_start_equity_lamports": 1_000_000,
    }


def _kill_payload() -> dict[str, Any]:
    return {"source": "paper", "origin": "file", "reason": "test kill"}


def _breaker_payload() -> dict[str, Any]:
    return {
        "source": "paper",
        "breaker": "exec_errors",
        "metric": "errors=5",
        "threshold": "errors<=3",
        "cooldown_s": 60,
    }


def _store_with(tmp_path: Path, type: str, payload: dict[str, Any]) -> LedgerStore:
    store = LedgerStore(tmp_path / "ledger.sqlite")
    _append(store, type, payload, "1")
    return store


def test_exit_row_set_is_exactly_rows_1_2_5_6_8() -> None:
    """The carve-out membership is pinned: exactly these rows, in R21 order."""
    assert EXIT_ROW_IDS == (
        "mode_live",
        "live_enable_env",
        "wallet_allowlist",
        "notional_cap",
        "adapter_registered",
    )
    assert [PRECONDITION_IDS.index(row_id) + 1 for row_id in EXIT_ROW_IDS] == list(_EXIT_NUMBERS)


def test_clean_state_exit_passes_while_entry_still_refused(tmp_path: Path) -> None:
    """No ledger and no arm record: exits pass (D18-4 default), entries refuse."""
    gate = _gate(tmp_path)
    assert gate.check_exit(now="2026-01-01") == []
    entry = gate.check_entry(now="2026-01-01")
    assert entry != []
    assert "confirmation_record" in entry
    assert "no_active_stop" in entry


def test_halt_set_exit_passes_entry_refused(tmp_path: Path) -> None:
    store = _store_with(tmp_path, "HaltSet", _halt_payload())
    try:
        gate = _gate(tmp_path, ledger=store)
        assert gate.check_exit(now="2026-01-01") == []
        entry = gate.check_entry(now="2026-01-01")
        assert "no_active_stop" in entry
        rows = {item.id: item for item in gate.evaluate(now="2026-01-01")}
        assert rows["no_active_stop"].met is False
        assert "halt" in rows["no_active_stop"].reason
    finally:
        store.close()


def test_kill_latched_exit_passes_entry_refused(tmp_path: Path) -> None:
    latch = killswitch_file(tmp_path / "var" / "desk")
    latch.parent.mkdir(parents=True, exist_ok=True)
    latch.write_text("test kill\n", encoding="utf-8")
    gate = _gate(tmp_path)
    assert gate.check_exit(now="2026-01-01") == []
    entry = gate.check_entry(now="2026-01-01")
    assert "no_active_stop" in entry


def test_kill_env_exit_passes_entry_refused(tmp_path: Path) -> None:
    gate = _gate(tmp_path, environ={"PUMPGROK_LIVE_ENABLE": "1", "PUMPGROK_KILLSWITCH": "1"})
    assert gate.check_exit(now="2026-01-01") == []
    assert "no_active_stop" in gate.check_entry(now="2026-01-01")


def test_breaker_open_exit_passes_entry_refused(tmp_path: Path) -> None:
    store = _store_with(tmp_path, "BreakerTripped", _breaker_payload())
    try:
        gate = _gate(tmp_path, ledger=store)
        assert gate.check_exit(now="2026-01-01") == []
        assert "no_active_stop" in gate.check_entry(now="2026-01-01")
    finally:
        store.close()


def test_expired_arm_exit_passes_entry_refused(tmp_path: Path) -> None:
    """Row 7 never meets without a verifier: entries refuse, exits skip it."""
    gate = _gate(tmp_path)
    assert gate.check_exit(now="2026-01-01") == []
    rows = {item.id: item for item in gate.evaluate(now="2026-01-01")}
    assert rows["confirmation_record"].met is False
    assert "confirmation_record" in gate.check_entry(now="2026-01-01")


def test_no_arm_record_exit_passes_entry_refused(tmp_path: Path) -> None:
    """D18-4 default: no arm record ever refuses an exit."""
    confirmation = tmp_path / "var" / "live_confirmation.json"
    assert not confirmation.exists()
    gate = _gate(tmp_path)
    assert gate.check_exit(now="2026-01-01") == []
    assert "confirmation_record" in gate.check_entry(now="2026-01-01")


def test_entry_still_needs_every_row(tmp_path: Path) -> None:
    """check_entry is the old check(): all nine rows, unchanged refusal lines."""
    gate = _gate(tmp_path)
    assert gate.check(now="2026-01-01") == gate.check_entry(now="2026-01-01")
    assert len(gate.evaluate(now="2026-01-01")) == 9


def test_non_exact_registry_refuses_exits(tmp_path: Path) -> None:
    """Row 8 fails closed: a registry holding anything but exactly signer."""

    class _ExtraRegistry:
        @staticmethod
        def available() -> tuple[str, ...]:
            return ("signer", "paper")

        @staticmethod
        def is_registered(name: str) -> bool:
            return True

    gate = _gate(tmp_path, registry=_ExtraRegistry())
    assert gate.check_exit(now="2026-01-01") == ["adapter_registered"]
    rows = {item.id: item for item in gate.evaluate(now="2026-01-01")}
    assert rows["adapter_registered"].met is False


def test_unreadable_registry_refuses_exits(tmp_path: Path) -> None:
    """Row 8 fails closed when the registry itself errors."""

    class _BrokenRegistry:
        @staticmethod
        def available() -> tuple[str, ...]:
            raise RuntimeError("registry offline")

    gate = _gate(tmp_path, registry=_BrokenRegistry())
    assert gate.check_exit(now="2026-01-01") == ["adapter_registered"]
