"""Paper-only exemption from the 15 % drawdown halt (INV-R-06, amended 2026-12-08).

Owner-directed and temporary, mirroring the daily-loss exemption
(``test_paper_daily_loss_exemption.py``): while the paper window runs, the
operator overlay may set ``[risk] paper_drawdown_halt_fraction`` in
(0.15, 1.0] so the paper desk does not halt on drawdown and keeps
generating learning evidence. ``drawdown_halt_fraction`` itself carries no
invariant cap and is never widened by the override; no live-mode path ever
reads the override, and ``run --mode live`` still exits 3. Unlike a
``daily_loss`` halt, a ``drawdown`` halt that trips under an override does
NOT self-clear at the UTC rollover (PR #191 scoped the release to
``daily_loss`` only).
"""

from __future__ import annotations

import os
import random
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from pumpgrok.cli import EXIT_LIVE, main
from pumpgrok.config.settings import ConfigError, load_settings
from pumpgrok.core.adapter import OrderRequest
from pumpgrok.core.ids import IdFactory
from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.ledger.store import LedgerStore, recreate_ledger_db
from pumpgrok.replay.clock import FixtureClock, format_ts_utc
from pumpgrok.replay.rng import make_rng
from pumpgrok.risk.engine import RiskEngine
from pumpgrok.tools.risk.halt_status import HaltStatusIn, run_halt_status

START = datetime(2026, 10, 21, 0, 0, 0, tzinfo=UTC).timestamp()
EQUITY = 10_000_000_000
TICKET = "SOL-20260201-001"
MINT_A = "So11111111111111111111111111111111111111112"


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(os.environ):
        if name.upper().startswith("PUMPGROK_"):
            monkeypatch.delenv(name, raising=False)


def _store(tmp_path: Path) -> LedgerStore:
    path = tmp_path / "ledger.sqlite"
    recreate_ledger_db(path)
    store = LedgerStore(str(path))
    store.set_meta("initial_equity_lamports", str(EQUITY))
    store.set_meta("source", "paper")
    return store


def _engine(
    store: LedgerStore, clock: FixtureClock, budget: RiskBudget | None = None, **kwargs: Any
) -> RiskEngine:
    kwargs.setdefault("get_reserves", lambda _mint: (42_000_000_000, 764_000_000_000_000))
    kwargs.setdefault("env", {})
    return RiskEngine(
        store=store,
        budget=budget if budget is not None else RiskBudget(),
        ids=IdFactory(clock, random.Random(11)),
        clock=clock,
        autonomy="autonomous-paper",
        **kwargs,
    )


def _buy(clock: FixtureClock, ids: IdFactory) -> OrderRequest:
    return OrderRequest(
        ticket_id=TICKET,
        mint=MINT_A,
        side="buy",
        decision_id=ids.ulid(),
        size_lamports=200_000_000,
        max_slippage_bps=50,
        approval_id=f"apr-{ids.ulid()}",
        correlation_id="test",
    )


def _fill(store: LedgerStore, clock: FixtureClock, ids: IdFactory, cash_delta: int) -> None:
    store.append(
        ts_utc=format_ts_utc(clock.now()),
        source="paper",
        correlation_id="test",
        idempotency_key=f"fill-{ids.ulid()}",
        type="FillRecorded",
        payload={
            "source": "paper",
            "order_id": ids.ulid(),
            "decision_id": ids.ulid(),
            "side": "sell",
            "mint": MINT_A,
            "filled_lamports": 0,
            "filled_units": 0,
            "filled_fraction": "1",
            "price_avg": "0.00001",
            "venue_fee_lamports": 0,
            "network_cost_lamports": 0,
            "cash_delta_lamports": cash_delta,
            "latency_s": "1.0",
            "venue_tx_ref": "",
        },
    )


def _round_trip(store: LedgerStore, clock: FixtureClock, ids: IdFactory) -> None:
    """Peak 12 SOL, equity back at the 10 SOL day start: a 16.7 % drawdown.

    The day's realised loss is zero, so the daily-loss halt cannot fire
    first; only the drawdown rule is exercised.
    """
    _fill(store, clock, ids, cash_delta=2_000_000_000)
    _fill(store, clock, ids, cash_delta=-2_000_000_000)


def _rollover(store: LedgerStore, clock: FixtureClock) -> None:
    store.append(
        ts_utc=format_ts_utc(clock.now()),
        source="paper",
        correlation_id="test",
        idempotency_key=f"rollover-{format_ts_utc(clock.now())[:10]}",
        type="DailyRollover",
        payload={
            "source": "paper",
            "day_utc": format_ts_utc(clock.now())[:10],
            "day_start_equity_lamports": EQUITY,
            "prior_day_json": "{}",
            "open_positions": [],
        },
    )


def test_paper_engine_with_override_trades_past_fifteen_percent(tmp_path: Path) -> None:
    """Override 1.0: a 16.7 % peak drawdown latches no halt; trading continues."""
    clock = FixtureClock(start=START)
    store = _store(tmp_path)
    try:
        ids = IdFactory(clock, make_rng(11))
        _round_trip(store, clock, ids)
        budget = RiskBudget(paper_drawdown_halt_fraction=Decimal("1.0"))
        engine = _engine(store, clock, budget)
        assert engine.evaluate_halts() is None
        assert engine.check(_buy(clock, ids), seat="bot-04-sniper").passed is True
        assert engine.check(_buy(clock, ids), seat="bot-04-sniper").passed is True
        assert store.read(types=["HaltSet"], limit=None) == []
    finally:
        store.close()


def test_settings_overlay_override_reaches_paper_engine(
    tmp_path: Path, clean_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The serve composes its engine from settings.risk; the overlay override flows through."""
    overlay = tmp_path / "operator.toml"
    overlay.write_text('[risk]\npaper_drawdown_halt_fraction = "1.0"\n', encoding="utf-8")
    monkeypatch.setenv("PUMPGROK_CONFIG", str(overlay))
    settings = load_settings()
    assert settings.risk.paper_drawdown_halt_fraction == Decimal("1.0")
    assert settings.risk.drawdown_halt_fraction == Decimal("0.15")

    clock = FixtureClock(start=START)
    store = _store(tmp_path)
    try:
        ids = IdFactory(clock, make_rng(11))
        _round_trip(store, clock, ids)
        engine = _engine(store, clock, settings.risk)
        assert engine.check(_buy(clock, ids), seat="bot-04-sniper").passed is True
        assert store.read(types=["HaltSet"], limit=None) == []
    finally:
        store.close()


def test_no_override_still_halts_at_fifteen_percent(tmp_path: Path) -> None:
    """Unset override: behaviour is exactly the pre-exemption desk (INV-R-06)."""
    clock = FixtureClock(start=START)
    store = _store(tmp_path)
    try:
        ids = IdFactory(clock, make_rng(11))
        _round_trip(store, clock, ids)
        engine = _engine(store, clock, RiskBudget())
        assert engine.evaluate_halts() == "drawdown"
        halts = store.read(types=["HaltSet"], limit=None)
        assert len(halts) == 1
        assert halts[0]["payload"]["reason"] == "drawdown"
    finally:
        store.close()


def test_live_mode_engine_never_reads_the_override(tmp_path: Path) -> None:
    """A config carrying the override cannot change a live engine's drawdown halt."""
    budget = RiskBudget(paper_drawdown_halt_fraction=Decimal("1.0"))
    assert budget.drawdown_halt_fraction == Decimal("0.15")
    assert budget.drawdown_halt_limit("live") == Decimal("0.15")
    assert budget.drawdown_halt_limit("paper") == Decimal("1.0")

    clock = FixtureClock(start=START)
    store = _store(tmp_path)
    try:
        ids = IdFactory(clock, make_rng(11))
        _round_trip(store, clock, ids)
        engine = _engine(store, clock, budget, mode="live")
        assert engine.evaluate_halts() == "drawdown"
        halts = store.read(types=["HaltSet"], limit=None)
        assert len(halts) == 1
        assert halts[0]["payload"]["reason"] == "drawdown"
    finally:
        store.close()


async def test_override_halt_keeps_drawdown_reason_and_stays_latched_at_rollover(
    tmp_path: Path,
) -> None:
    """Override 0.16, 16.7 % drawdown: trips as drawdown and does NOT release (PR #191)."""
    clock = FixtureClock(start=START)
    store = _store(tmp_path)
    try:
        ids = IdFactory(clock, make_rng(11))
        _round_trip(store, clock, ids)
        budget = RiskBudget(paper_drawdown_halt_fraction=Decimal("0.16"))
        engine = _engine(store, clock, budget)
        decision = engine.check(_buy(clock, ids), seat="bot-04-sniper")
        assert decision.reason == "drawdown_halt"
        halts = store.read(types=["HaltSet"], limit=None)
        assert len(halts) == 1
        assert halts[0]["payload"]["reason"] == "drawdown"
        status = await run_halt_status(HaltStatusIn(), store, None, clock)
        assert status["halted"] is True
        assert status["drawdown_halt"] is True
        clock.advance_to(START + 86_400.0)
        _rollover(store, clock)
        status = await run_halt_status(HaltStatusIn(), store, None, clock)
        assert status["halted"] is True
        assert status["drawdown_halt"] is True
        assert engine.check(_buy(clock, ids), seat="bot-04-sniper").reason == "halted"
        assert store.read(types=["HaltCleared"], limit=None) == []
    finally:
        store.close()


@pytest.mark.parametrize("value", ["0.15", "0.10", "0", "-0.5", "1.01", "2"])
def test_override_out_of_range_values_are_rejected(value: str) -> None:
    """Out-of-range overrides are refused at load, never silently treated as unset."""
    with pytest.raises(ValidationError):
        RiskBudget(paper_drawdown_halt_fraction=Decimal(value))


@pytest.mark.parametrize("value", ["0.151", "0.5", "1.0"])
def test_override_in_range_values_load(value: str) -> None:
    budget = RiskBudget(paper_drawdown_halt_fraction=Decimal(value))
    assert budget.paper_drawdown_halt_fraction == Decimal(value)
    assert budget.drawdown_halt_fraction == Decimal("0.15")


def test_override_env_out_of_range_fails_startup(
    clean_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The loader surfaces a bad override as a startup failure, like the daily-loss one."""
    monkeypatch.setenv("PUMPGROK_RISK__PAPER_DRAWDOWN_HALT_FRACTION", "0.10")
    with pytest.raises(ConfigError) as excinfo:
        load_settings()
    assert "paper_drawdown_halt_fraction" in str(excinfo.value)


def test_live_run_still_exits_3_with_override_in_overlay(
    tmp_path: Path, clean_env: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """The live gate outcome is unchanged when the overlay carries the override."""
    overlay = tmp_path / "operator.toml"
    overlay.write_text('[risk]\npaper_drawdown_halt_fraction = "1.0"\n', encoding="utf-8")
    monkeypatch.setenv("PUMPGROK_CONFIG", str(overlay))
    monkeypatch.chdir(tmp_path)
    code = main(["run", "--mode", "live", "--once"])
    assert code == EXIT_LIVE
    assert "No transaction was attempted." in capsys.readouterr().err
