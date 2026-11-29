"""LIV-15 autonomous_live mint (criterion 17 live half): armed, verified, listed.

A live-source exit/flatten sell is minted ``autonomous_live`` if and only if
a live position is open AND the arm record is valid AND the verification
condition holds AND the strategy is listed. Any missing condition refuses
without minting; paper paths are byte-identical (existing engine tests pass
unmodified, plus one explicit paper pin below).
"""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

import pytest

from pumpgrok.core.adapter import OrderRequest
from pumpgrok.core.ids import IdFactory
from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import FixtureClock, format_ts_utc
from pumpgrok.risk.engine import RiskEngine
from pumpgrok.risk.engine.steps import LiveExitAuthorization

_START = 1_792_540_800.0
_MINT = "So11111111111111111111111111111111111111112"
_TICKET = "SOL-20260201-001"
_STRATEGY = "alpha"


def _position_payload(clock: FixtureClock, units: int) -> dict[str, Any]:
    return {
        "source": "paper",
        "mint": _MINT,
        "price_entry": "0.00001",
        "token_units": units,
        "cost_basis_lamports": 1_000_000,
        "opened_ts_utc": format_ts_utc(clock.now()),
        "symbol": "TST",
        "creator": "creator-1",
        "ticket_id": _TICKET,
        "score": "0.8",
    }


def _open_position(store: LedgerStore, clock: FixtureClock, units: int = 3_000_000) -> None:
    store.append(
        ts_utc=format_ts_utc(clock.now()),
        source="paper",
        correlation_id="live-mint-position",
        idempotency_key="live-mint|position",
        type="PositionOpened",
        payload=_position_payload(clock, units),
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


def _engine(
    store: LedgerStore,
    clock: FixtureClock,
    resolver: Any | None,
    autonomy: str = "manual-ticket",
) -> RiskEngine:
    kwargs: dict[str, Any] = {"live_exit_resolver": resolver}
    return RiskEngine(
        store=store,
        budget=RiskBudget(),
        ids=IdFactory(clock, random.Random(11)),
        clock=clock,
        autonomy=autonomy,  # type: ignore[arg-type]
        get_reserves=lambda _mint: (42_000_000_000, 764_000_000_000_000),
        **kwargs,
    )


def _authorized(
    state: Any, order: Any, exit_reason: str | None, strategy_id: str | None
) -> LiveExitAuthorization:
    assert strategy_id == _STRATEGY
    return LiveExitAuthorization(
        position_open=True, arm_valid=True, verified=True, strategy_listed=True
    )


def test_mint_when_armed_verified_listed_with_open_position(tmp_path: Path) -> None:
    clock = FixtureClock(start=_START)
    ids = IdFactory(clock, random.Random(11))
    store = LedgerStore(tmp_path / "ledger.sqlite")
    _open_position(store, clock)
    try:
        engine = _engine(store, clock, _authorized)
        order = _sell(ids)
        decision = engine.check(
            order,
            seat="bot-06-exit",
            exit_reason="stop_loss",
            source="live",
            strategy_id=_STRATEGY,
        )
        assert decision.passed is True, decision.reason
        assert decision.approval is not None
        assert decision.approval.kind == "autonomous_live"
        assert decision.approval.approved_by == "risk_engine"
        assert decision.approval.matches(order) is True
        assert decision.approval_id == decision.approval.id
    finally:
        store.close()


@pytest.mark.parametrize(
    "drop",
    ["position_open", "arm_valid", "verified", "strategy_listed"],
)
def test_each_missing_condition_refuses_without_minting(tmp_path: Path, drop: str) -> None:
    clock = FixtureClock(start=_START)
    ids = IdFactory(clock, random.Random(11))
    store = LedgerStore(tmp_path / "ledger.sqlite")
    _open_position(store, clock)

    def resolver(
        state: Any, order: Any, exit_reason: str | None, strategy_id: str | None
    ) -> LiveExitAuthorization:
        fields = {
            "position_open": True,
            "arm_valid": True,
            "verified": True,
            "strategy_listed": True,
        }
        fields[drop] = False
        return LiveExitAuthorization(**fields)  # type: ignore[arg-type]

    try:
        engine = _engine(store, clock, resolver)
        decision = engine.check(
            _sell(ids),
            seat="bot-06-exit",
            exit_reason="stop_loss",
            source="live",
            strategy_id=_STRATEGY,
        )
        assert decision.passed is False
        assert decision.reason == "approval_missing"
        assert decision.approval is None
    finally:
        store.close()


def test_no_open_position_refuses_even_when_resolver_authorises(tmp_path: Path) -> None:
    """The engine's own holding check ANDs the resolver: no position, no mint."""
    clock = FixtureClock(start=_START)
    ids = IdFactory(clock, random.Random(11))
    store = LedgerStore(tmp_path / "ledger.sqlite")
    try:
        engine = _engine(store, clock, _authorized)
        decision = engine.check(
            _sell(ids),
            seat="bot-06-exit",
            exit_reason="stop_loss",
            source="live",
            strategy_id=_STRATEGY,
        )
        assert decision.passed is False
        assert decision.reason == "approval_missing"
        assert decision.approval is None
    finally:
        store.close()


def test_missing_resolver_refuses_live_exits(tmp_path: Path) -> None:
    """No resolver wired (the default): every live exit refuses fail-closed."""
    clock = FixtureClock(start=_START)
    ids = IdFactory(clock, random.Random(11))
    store = LedgerStore(tmp_path / "ledger.sqlite")
    _open_position(store, clock)
    try:
        engine = _engine(store, clock, None)
        decision = engine.check(
            _sell(ids),
            seat="bot-06-exit",
            exit_reason="stop_loss",
            source="live",
            strategy_id=_STRATEGY,
        )
        assert decision.passed is False
        assert decision.reason == "approval_missing"
    finally:
        store.close()


def test_broken_resolver_refuses_fail_closed(tmp_path: Path) -> None:
    """A raising or non-conforming resolver refuses rather than minting."""

    def raising(state: Any, order: Any, reason: str | None, sid: str | None) -> Any:
        raise RuntimeError("arm service offline")

    clock = FixtureClock(start=_START)
    ids = IdFactory(clock, random.Random(11))
    store = LedgerStore(tmp_path / "ledger.sqlite")
    _open_position(store, clock)
    try:
        engine = _engine(store, clock, raising)
        refused = engine.check(
            _sell(ids),
            seat="bot-06-exit",
            exit_reason="stop_loss",
            source="live",
            strategy_id=_STRATEGY,
        )
        assert refused.passed is False

        engine = _engine(store, clock, lambda *args: "yes")
        refused = engine.check(
            _sell(ids),
            seat="bot-06-exit",
            exit_reason="stop_loss",
            source="live",
            strategy_id=_STRATEGY,
        )
        assert refused.passed is False
    finally:
        store.close()


def test_live_buys_never_mint(tmp_path: Path) -> None:
    """The carve-out is exit-only: live buys refuse even when fully authorised."""
    clock = FixtureClock(start=_START)
    ids = IdFactory(clock, random.Random(11))
    store = LedgerStore(tmp_path / "ledger.sqlite")
    _open_position(store, clock)
    try:
        engine = _engine(store, clock, _authorized)
        decision = engine.check(_buy(ids), seat="bot-04-sniper", source="live")
        assert decision.passed is False
        assert decision.approval is None
    finally:
        store.close()


def test_paper_system_exit_still_mints_autonomous_paper(tmp_path: Path) -> None:
    """Paper paths are byte-identical: system exits mint autonomous_paper."""
    clock = FixtureClock(start=_START)
    ids = IdFactory(clock, random.Random(11))
    store = LedgerStore(tmp_path / "ledger.sqlite")
    try:
        engine = _engine(store, clock, _authorized)
        order = _sell(ids)
        decision = engine.check(order, seat="bot-06-exit", exit_reason="kill_flatten")
        assert decision.passed is True
        assert decision.approval is not None
        assert decision.approval.kind == "autonomous_paper"
    finally:
        store.close()
