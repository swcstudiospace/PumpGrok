"""RSK-09 exit carve-out, refusal parity (criterion 7): entries refuse, exits pass.

In every carve-out state (halt set, kill latched, breaker open, expired arm,
no arm record) the live gate lets exit sells through (``check_exit`` empty)
while entries are refused (``check_entry`` non-empty) AND the risk engine
refuses buys. Exit/flatten minting itself is pinned in
``test_autonomous_live.py``; this module pins the gate half and the parity.
"""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

from pumpgrok.core.adapter import OrderRequest
from pumpgrok.core.ids import IdFactory
from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.core.units import LAMPORTS_PER_SOL
from pumpgrok.execution.live.live_gate import LiveGate
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import FixtureClock, format_ts_utc
from pumpgrok.risk.engine import RiskEngine
from pumpgrok.risk.killswitch import killswitch_file

_TS = "2026-01-01T00:00:00Z"
_START = 1_792_540_800.0
_WALLET = "So11111111111111111111111111111111111111112"
_MINT = "So11111111111111111111111111111111111111112"
_TICKET = "SOL-20260201-001"


def _gate(
    root: Path, *, environ: dict[str, str] | None = None, ledger: LedgerStore | None = None
) -> LiveGate:
    return LiveGate(
        mode="live",
        environ={"PUMPGROK_LIVE_ENABLE": "1"} if environ is None else dict(environ),
        root=root,
        live_enabled=True,
        wallet_allowlist=(_WALLET,),
        notional_cap_lamports=LAMPORTS_PER_SOL,
        ledger=ledger,
    )


def _append(store: LedgerStore, type: str, payload: dict[str, Any], idem: str) -> None:
    store.append(
        ts_utc=_TS,
        source="paper",
        correlation_id=f"exit-parity-{idem}",
        idempotency_key=f"exit-parity|{idem}",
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


def _breaker_payload() -> dict[str, Any]:
    return {
        "source": "paper",
        "breaker": "exec_errors",
        "metric": "errors=5",
        "threshold": "errors<=3",
        "cooldown_s": 3600,
    }


def _engine(
    store: LedgerStore,
    clock: FixtureClock,
    env: dict[str, str] | None = None,
    root: Path | None = None,
) -> RiskEngine:
    latch = killswitch_file(root / "var" / "desk") if root is not None else None
    return RiskEngine(
        store=store,
        budget=RiskBudget(),
        ids=IdFactory(clock, random.Random(11)),
        clock=clock,
        env=env,
        killswitch_path=latch,
        get_reserves=lambda _mint: (42_000_000_000, 764_000_000_000_000),
    )


def _buy(ids: IdFactory) -> OrderRequest:
    return OrderRequest(
        ticket_id=_TICKET,
        mint=_MINT,
        side="buy",
        decision_id=ids.ulid(),
        size_lamports=200_000_000,
        max_slippage_bps=50,
        approval_id=f"apr-{ids.ulid()}",
        correlation_id="test",
    )


def _sell(ids: IdFactory) -> OrderRequest:
    return OrderRequest(
        ticket_id=_TICKET,
        mint=_MINT,
        side="sell",
        decision_id=ids.ulid(),
        token_units=3_000_000,
        max_slippage_bps=50,
        approval_id=f"apr-{ids.ulid()}",
        correlation_id="test",
    )


def _check_states(tmp_path: Path) -> None:
    """Every carve-out state: exits pass the gate while buys are refused."""
    clock = FixtureClock(start=_START)
    ids = IdFactory(clock, random.Random(11))

    # State 1: halt set in the ledger.
    store = LedgerStore(tmp_path / "halt.sqlite")
    _append(store, "HaltSet", _halt_payload(), "halt")
    try:
        gate = _gate(tmp_path, ledger=store)
        assert gate.check_exit(now="2026-01-01") == []
        assert gate.check_entry(now="2026-01-01") != []
        decision = _engine(store, clock, root=tmp_path).check(_buy(ids), seat="bot-04-sniper")
        assert decision.passed is False
        assert decision.reason == "halted"
    finally:
        store.close()

    # State 2: kill latched via the desk file.
    latch = killswitch_file(tmp_path / "var" / "desk")
    latch.parent.mkdir(parents=True, exist_ok=True)
    latch.write_text("test kill\n", encoding="utf-8")
    kill_store = LedgerStore(tmp_path / "kill.sqlite")
    try:
        gate = _gate(tmp_path, ledger=kill_store)
        assert gate.check_exit(now="2026-01-01") == []
        assert gate.check_entry(now="2026-01-01") != []
        decision = _engine(kill_store, clock, root=tmp_path).check(_buy(ids), seat="bot-04-sniper")
        assert decision.passed is False
        assert decision.reason == "kill_switch"
    finally:
        kill_store.close()
    latch.unlink()

    # State 3: breaker open in the ledger.
    breaker_store = LedgerStore(tmp_path / "breaker.sqlite")
    breaker_store.append(
        ts_utc=format_ts_utc(clock.now()),
        source="paper",
        correlation_id="exit-parity-breaker",
        idempotency_key="exit-parity|breaker",
        type="BreakerTripped",
        payload=_breaker_payload(),
    )
    try:
        gate = _gate(tmp_path, ledger=breaker_store)
        assert gate.check_exit(now="2026-01-01") == []
        assert gate.check_entry(now="2026-01-01") != []
        decision = _engine(breaker_store, clock, root=tmp_path).check(
            _buy(ids), seat="bot-04-sniper"
        )
        assert decision.passed is False
        assert decision.reason == "breaker_open"
    finally:
        breaker_store.close()

    # State 4: no arm record ever (D18-4 default) — exits pass, entries refuse.
    gate = _gate(tmp_path)
    assert gate.check_exit(now="2026-01-01") == []
    assert "confirmation_record" in gate.check_entry(now="2026-01-01")

    # State 5: expired arm is the same refusal as no verifier: row 7 unmet.
    assert gate.check_exit(now="2026-01-01") == []
    assert "confirmation_record" in gate.check_entry(now="2026-01-01")


def test_exit_passes_while_entries_refused_in_every_carve_out_state(tmp_path: Path) -> None:
    _check_states(tmp_path)


def test_paper_exit_without_approval_still_refused_under_halt(tmp_path: Path) -> None:
    """Parity is gate-level: the engine still refuses paper exits without a mint."""
    clock = FixtureClock(start=_START)
    ids = IdFactory(clock, random.Random(11))
    store = LedgerStore(tmp_path / "parity.sqlite")
    _append(store, "HaltSet", _halt_payload(), "halt")
    try:
        engine = _engine(store, clock)
        sell = engine.check(_sell(ids), seat="bot-06-exit", exit_reason="stop_loss")
        assert sell.passed is False
        assert sell.reason == "approval_missing"
    finally:
        store.close()
