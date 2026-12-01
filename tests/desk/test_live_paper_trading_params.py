"""Trading wiring params on the live paper roots (PumpMuse v5 Phase 1).

Two composition seams the serve wiring needs, both defaulting to the
historical behaviour:

- ``build_live_paper(..., autonomy=...)`` hands the operator level to the
  intent router, so a level read once from the operator ledger is the level
  the router enforces (below it, intents are journaled refusals).
- ``build_live_paper_root(..., handler=..., autonomy=...)`` installs a real
  event consumer on the root's bridge (default: the no-consumer wiring) and
  the operator level on the root's risk engine (default: manual-ticket).
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from datafeed.readonly_double import ReadOnlyDouble
from pumpgrok.core.adapter import ExecutionMode, OrderRequest
from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.datafeed.events import CurveObservation
from pumpgrok.events.models import Event, EventKind
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import FixtureClock, format_ts_utc
from pumpgrok.risk.limits import EngineLimits
from pumpgrok.strategies.base import Intent
from pumpgrok.supervisor.live_paper import build_live_paper, build_live_paper_root

ENDPOINT = "https://rpc.example.invalid"
START = 1_767_225_600.0
MINT = "So11111111111111111111111111111111111111112"
PARAMS = {"momentum_breakout": {"breakout_bps": 100}}


def _intent() -> Intent:
    return Intent(
        strategy_id="momentum_breakout",
        side="buy",
        mint=MINT,
        size_lamports=1_000_000,
        reason="test",
    )


async def test_router_refuses_below_autonomy_with_journal_row(tmp_path: Path) -> None:
    store = LedgerStore(str(tmp_path / "ledger.sqlite"))
    placed: list[OrderRequest] = []

    async def place(request: OrderRequest) -> None:
        placed.append(request)

    desk = build_live_paper(
        mode=ExecutionMode.PAPER,
        store=store,
        clock=FixtureClock(START),
        place=place,
        params=PARAMS,
        autonomy="manual-ticket",
    )
    result = await desk.router.route(_intent())
    assert result.status == "refused"
    assert placed == []
    notes = store.read(types=["JournalNote"], limit=None)
    assert any("intent refused" in str(row["payload"].get("text", "")) for row in notes)
    store.close()


async def test_router_places_at_autonomous_paper(tmp_path: Path) -> None:
    store = LedgerStore(str(tmp_path / "ledger.sqlite"))
    placed: list[OrderRequest] = []

    async def place(request: OrderRequest) -> None:
        placed.append(request)

    desk = build_live_paper(
        mode=ExecutionMode.PAPER,
        store=store,
        clock=FixtureClock(START),
        place=place,
        params=PARAMS,
        autonomy="autonomous-paper",
    )
    result = await desk.router.route(_intent())
    assert result.status == "placed"
    assert len(placed) == 1
    assert placed[0].mint == MINT
    store.close()


async def _build_root(tmp_path: Path, **kwargs: Any) -> Any:
    return await build_live_paper_root(
        mode="paper",
        endpoint=ENDPOINT,
        transport=ReadOnlyDouble(),
        clock=FixtureClock(START),
        rng_seed=7,
        data_dir=tmp_path / "desk",
        budget=RiskBudget(),
        limits=EngineLimits(),
        max_age_s=10.0,
        max_observations=4,
        **kwargs,
    )


async def test_root_defaults_keep_manual_ticket(tmp_path: Path) -> None:
    root = await _build_root(tmp_path)
    try:
        assert root.risk._autonomy == "manual-ticket"
    finally:
        root.close()


async def test_root_autonomy_reaches_the_risk_engine(tmp_path: Path) -> None:
    root = await _build_root(tmp_path, autonomy="autonomous-paper")
    try:
        assert root.risk._autonomy == "autonomous-paper"
    finally:
        root.close()


async def test_root_refuses_an_unknown_autonomy_level(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="autonomy"):
        await _build_root(tmp_path, autonomy="full-send")  # type: ignore[arg-type]


async def test_root_handler_receives_curve_ticks_once_bus_started(tmp_path: Path) -> None:
    received: list[Event] = []

    async def handler(event: Event) -> None:
        received.append(event)

    root = await _build_root(tmp_path, handler=handler)
    try:
        await root.bridge.bus.start()
        await root.bridge.publish(
            CurveObservation(
                mint=MINT,
                ts_utc=format_ts_utc(START),
                s_lamports=42_000_000_000,
                t_units=766_428_571_428_571,
                complete=False,
                source="rpc",
            )
        )
        for _ in range(200):
            if received:
                break
            await asyncio.sleep(0)
        assert [event.kind for event in received] == [EventKind.curve_tick]
        assert received[0].payload["S"] == 42_000_000_000
        assert received[0].payload["T"] == 766_428_571_428_571
    finally:
        await root.bridge.bus.shutdown()
        root.close()
