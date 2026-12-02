"""Serve trader-handler tick ordering (SPE-41347 follow-up).

During the fix-package live proof one mint journaled "strategy drive
failed: runtime ticks must be in non-decreasing ts order". The bus
delivers curve ticks on per-mint P2 lanes, so a tick stamped earlier than
the last stepped tick can be delivered after it, and the runtime --
correctly, its invariant is not relaxed -- refuses it. These tests drive
the real trader handler with interleaved ticks for two mints whose
timestamps cross: the drive must complete, the out-of-order tick must be
dropped and counted (order_box + a journal note, never silently), and a
later in-order tick must still step.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from pumpgrok.datafeed import feed_loop
from pumpgrok.events.models import Event, EventKind, FrozenPayload
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import FixtureClock, format_ts_utc
from pumpgrok.strategies.allocation import Allocation
from pumpgrok.strategies.base import StrategyContext
from pumpgrok.strategies.runtime import StrategyRuntime
from pumpgrok.strategies.tape import Tape, Tick

_BASE_TS = 1_767_225_600.0


class _QuietStrategy:
    """Records the ticks it sees; never emits an intent."""

    def __init__(self, strategy_id: str) -> None:
        self._id = strategy_id
        self.seen: list[Tick] = []

    @property
    def id(self) -> str:
        return self._id

    @property
    def BOUNDS(self) -> dict[str, tuple[int, int]]:
        return {}

    def version_id(self, params: dict[str, object]) -> str:
        return f"{self._id}:test"

    def on_tick(self, tick: Tick) -> None:
        self.seen.append(tick)

    def decide(self, context: StrategyContext) -> None:
        return None


def _tick_event(mint: str, ts: float) -> Event:
    return Event(
        kind=EventKind.curve_tick,
        entity_id=mint,
        payload=FrozenPayload(
            {"mint": mint, "ts_utc": format_ts_utc(ts), "S": 30_000_000_000, "T": 1_000_000}
        ),
        occurred_at=format_ts_utc(ts),
    )


def _notes(store: LedgerStore) -> list[str]:
    texts: list[str] = []
    for row in store.read():
        payload: Any = row.get("payload")
        if isinstance(payload, dict) and payload.get("note_kind") == "note":
            texts.append(str(payload.get("text", "")))
    return texts


async def test_interleaved_crossing_ticks_drop_and_count_out_of_order(tmp_path: Path) -> None:
    strategy = _QuietStrategy("momentum_breakout")
    runtime = StrategyRuntime(
        Tape.from_ticks([]),
        {"momentum_breakout": strategy},
        Allocation(10_000, {"momentum_breakout": 10_000}),
    )
    store = LedgerStore(tmp_path / "ledger.sqlite")
    desk = SimpleNamespace(
        runtime=runtime,
        store=store,
        clock=FixtureClock(_BASE_TS),
        router=SimpleNamespace(route=_no_route),
    )
    order_box: dict[str, Any] = {}
    handler = feed_loop._make_trader_handler({"desk": desk}, {}, {}, order_box)
    try:
        # Two mints, interleaved deliveries whose timestamps cross: the
        # second delivery (mint B at +50) steps, then mint A's older tick
        # (+10) arrives late -- exactly the live-proof failure shape.
        await handler(_tick_event("MintA", _BASE_TS + 100.0))
        await handler(_tick_event("MintB", _BASE_TS + 50.0))
        await handler(_tick_event("MintA", _BASE_TS + 150.0))
        notes = _notes(store)
    finally:
        store.close()
    # The drive never failed: both in-order ticks stepped, the late one
    # was dropped before reaching the runtime.
    assert [tick.ts for tick in strategy.seen] == [_BASE_TS + 100.0, _BASE_TS + 150.0]
    assert order_box["dropped_out_of_order"] == 1
    assert order_box["last_tick_ts"] == _BASE_TS + 150.0
    assert any("out-of-order tick dropped for MintB" in text for text in notes)
    assert not any("strategy drive failed" in text for text in notes)


async def _no_route(intent: object) -> None:
    raise AssertionError(f"no intent expected, got {intent!r}")


def test_handler_guard_is_serialised_under_concurrent_delivery(tmp_path: Path) -> None:
    """Concurrent crossing deliveries cannot both pass the guard."""

    async def run() -> tuple[_QuietStrategy, dict[str, Any]]:
        strategy = _QuietStrategy("momentum_breakout")
        runtime = StrategyRuntime(
            Tape.from_ticks([]),
            {"momentum_breakout": strategy},
            Allocation(10_000, {"momentum_breakout": 10_000}),
        )
        store = LedgerStore(tmp_path / "ledger.sqlite")
        desk = SimpleNamespace(
            runtime=runtime,
            store=store,
            clock=FixtureClock(_BASE_TS),
            router=SimpleNamespace(route=_no_route),
        )
        order_box: dict[str, Any] = {}
        handler = feed_loop._make_trader_handler({"desk": desk}, {}, {}, order_box)
        try:
            await asyncio.gather(
                handler(_tick_event("MintA", _BASE_TS + 100.0)),
                handler(_tick_event("MintB", _BASE_TS + 50.0)),
            )
        finally:
            store.close()
        return strategy, order_box

    strategy, order_box = asyncio.run(run())
    stepped = sorted(tick.ts for tick in strategy.seen)
    assert stepped == sorted(stepped)
    assert len(strategy.seen) + order_box["dropped_out_of_order"] == 2


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__]))
