"""RSK-06 choke point (criterion 17 guard half): no order reaches a signer past a check.

A refused risk check yields no approval, no approval id, and no ledger write
a signer could consume. The desk paths that could carry an order (paper
adapter, replay, the refusing stub) each refuse without a passing check, and
the registry offers no alternate adapter name a direct frame could use.
"""

from __future__ import annotations

import random
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from pumpgrok.core.adapter import OrderRequest
from pumpgrok.core.errors import LiveGateError
from pumpgrok.core.ids import IdFactory
from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.execution import build_paper_adapter
from pumpgrok.execution.live import registry
from pumpgrok.execution.live.live_adapter import LiveAdapterStub
from pumpgrok.execution.live.live_gate import LiveGate
from pumpgrok.execution.live.registry import UnknownLiveAdapterError
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import FixtureClock, format_ts_utc
from pumpgrok.replay.rng import make_rng
from pumpgrok.risk.engine import RiskEngine
from pumpgrok.risk.engine.steps import LiveExitAuthorization

_START = 1_792_540_800.0
_MINT = "So11111111111111111111111111111111111111112"
_TICKET = "SOL-20260201-001"
_S0 = 42_000_000_000
_T0 = 764_000_000_000_000


def _halt_store(tmp_path: Path) -> LedgerStore:
    store = LedgerStore(tmp_path / "ledger.sqlite")
    store.append(
        ts_utc="2026-01-01T00:00:00Z",
        source="paper",
        correlation_id="choke-halt",
        idempotency_key="choke|halt",
        type="HaltSet",
        payload={
            "source": "paper",
            "reason": "manual",
            "detail": "choke test halt",
            "equity_lamports": 1_000_000,
            "day_start_equity_lamports": 1_000_000,
        },
    )
    return store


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


def _authorized(
    state: Any, order: Any, exit_reason: str | None, strategy_id: str | None
) -> LiveExitAuthorization:
    return LiveExitAuthorization(
        position_open=True, arm_valid=True, verified=True, strategy_listed=True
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


def test_refused_check_yields_no_approval_and_no_consumable_write(tmp_path: Path) -> None:
    """A halted buy: no mint, no id, and no ApprovalRecorded row to consume."""
    clock = FixtureClock(start=_START)
    ids = IdFactory(clock, random.Random(11))
    store = _halt_store(tmp_path)
    try:
        engine = RiskEngine(
            store=store,
            budget=RiskBudget(),
            ids=IdFactory(clock, random.Random(11)),
            clock=clock,
            live_exit_resolver=_authorized,
            get_reserves=lambda _mint: (_S0, _T0),
        )
        order = _buy(ids)
        decision = engine.check(order, seat="bot-04-sniper")
        assert decision.passed is False
        assert decision.reason == "halted"
        assert decision.approval is None
        # The id is only the echo of the presented (unvalidated) id: nothing
        # was minted, and the ledger holds no row a signer could consume.
        assert decision.approval_id == order.approval_id
        recorded = [
            event
            for event in store.read(limit=None)
            if event["type"] == "ApprovalRecorded"
        ]
        assert recorded == []
    finally:
        store.close()

def test_refused_exit_places_no_frame_through_the_desk(tmp_path: Path) -> None:
    """Paper adapter: a refused sell writes no OrderPlaced and fills nothing."""
    import asyncio

    from pumpgrok.core.errors import OrderRejectedError

    clock = FixtureClock(start=_START)
    store = LedgerStore(tmp_path / "ledger.sqlite")
    store.set_meta("initial_equity_lamports", "10000000000")
    store.set_meta("source", "paper")
    ids = IdFactory(clock, make_rng(7))
    try:
        engine = RiskEngine(
            store=store,
            budget=RiskBudget(),
            ids=IdFactory(clock, random.Random(7)),
            clock=clock,
            get_reserves=lambda _mint: (_S0, _T0),
        )
        adapter = build_paper_adapter(
            SimpleNamespace(),
            store=store,
            risk=engine,
            ids=ids,
            clock=clock,
            rng=make_rng(7),
            source="paper",
            p_drop=0.0,
        )
        order = _sell(ids)

        async def _refused_place() -> None:
            task = asyncio.create_task(
                adapter.place(order, seat="bot-06-exit", correlation_id="test")
            )
            for _ in range(400):
                if task.done():
                    break
                clock.advance_to(clock.now() + 1.0)
                await asyncio.sleep(0)
            await task

        with pytest.raises(OrderRejectedError):
            asyncio.run(_refused_place())
        kinds = [event["type"] for event in store.read(limit=None)]
        assert "OrderPlaced" not in kinds
        assert "FillRecorded" not in kinds
    finally:
        store.close()


def test_direct_stub_calls_refuse_and_journal(tmp_path: Path) -> None:
    """The refusing stub emits no frame: every method raises, journaling the attempt."""
    clock = FixtureClock(start=_START)
    ids = IdFactory(clock, random.Random(11))
    store = LedgerStore(tmp_path / "ledger.sqlite")
    try:
        gate = LiveGate(
            mode="live",
            environ={},
            root=tmp_path,
            live_enabled=False,
            wallet_allowlist=(),
            notional_cap_lamports=None,
        )
        stub = LiveAdapterStub(gate=gate, ledger=store, clock=clock, ids=ids)
        order = _sell(ids)
        with pytest.raises(LiveGateError):
            import asyncio

            asyncio.run(stub.place(order))
        attempts = [
            event for event in store.read(limit=None) if event["type"] == "LiveWriteAttempted"
        ]
        assert len(attempts) == 1
        assert attempts[0]["payload"]["method"] == "place"
    finally:
        store.close()


def test_registry_offers_no_bypass_construction() -> None:
    """Unknown adapter names raise: a direct frame has no alternate path to a signer."""
    with pytest.raises(UnknownLiveAdapterError):
        registry.create("paper")
    with pytest.raises(UnknownLiveAdapterError):
        registry.create("")
    with pytest.raises(UnknownLiveAdapterError):
        registry.get("direct")
    assert registry.available() == ("signer",)
