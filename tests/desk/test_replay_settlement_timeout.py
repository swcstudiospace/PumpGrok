"""Settlement is excluded from the seat cycle timeout (owner ruling, 2026-12-11).

In replay a seat cycle runs under the fixture clock's 30 s virtual-time
timeout, and order settlement steps virtual time while the paper adapter's
seeded confirmation latency elapses. In candidate-burst regions one sniper
cycle's aggregate settlement latency exceeds 30 virtual seconds, so the
cycle was counted as crashed and run_once_replay aborted the whole
evaluation (Wave 1-B findings). The ruling: settlement's virtual-time
advancement must not count against the cycle's timeout budget; every
settlement still happens, in the same order, with the same fills and
ledger timestamps - only the timeout accounting changes. A cycle that
burns its budget on non-settlement time must still crash exactly as
before. Virtual time only; no wall clock.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from pumpgrok.ledger.store import LedgerStore, recreate_ledger_db
from pumpgrok.replay.clock import FixtureClock
from pumpgrok.replay.rng import make_rng
from pumpgrok.supervisor.scheduler.replay_runtime import _settle_on_virtual_time
from pumpgrok.supervisor.seat_task import SeatContext, SeatTask

BASE = 1_000_000.0
SNIPER = "bot-04-sniper"
EQUITY = 10_000_000_000


def _store(tmp_path: Path) -> LedgerStore:
    path = tmp_path / "ledger.sqlite"
    recreate_ledger_db(path)
    store = LedgerStore(str(path))
    store.set_meta("initial_equity_lamports", str(EQUITY))
    return store


def _ctx(store: LedgerStore, clock: FixtureClock) -> SeatContext:
    return SeatContext(
        seat_id=SNIPER,
        clock=clock,
        rng=make_rng(11),
        store=store,
        source="replay",
        correlation_id="desk",
    )


async def test_settle_on_virtual_time_runs_past_the_cycle_timeout() -> None:
    clock = FixtureClock(start=0.0)
    async with clock.timeout(30.0):
        await _settle_on_virtual_time(clock, clock.sleep(120.0))
    # The settle loop notices completion one 0.25 s step after the wake, so
    # it lands on 120.0 or one step past - its pre-existing behaviour.
    assert 120.0 <= clock.now() <= 120.25


async def test_settling_cycle_is_not_a_crash(tmp_path: Path) -> None:
    clock = FixtureClock(start=BASE)
    store = _store(tmp_path)
    try:

        async def settling(ctx: SeatContext) -> dict[str, Any]:
            # One order whose seeded latency (120 virtual seconds) far
            # exceeds the 30 s cycle timeout: settlement bookkeeping only.
            await _settle_on_virtual_time(clock, clock.sleep(120.0))
            return {"orders": 1}

        task = SeatTask(SNIPER, 1.0, settling, clock=clock, rng=make_rng(11), store=store)
        assert await task.run_guarded(_ctx(store, clock)) == "ok"
        assert task.crashes == 0
        assert task.last_ok is True
        assert BASE + 120.0 <= clock.now() <= BASE + 120.25
    finally:
        store.close()


async def test_cycle_burning_non_settlement_time_still_crashes(tmp_path: Path) -> None:
    clock = FixtureClock(start=BASE)
    store = _store(tmp_path)
    try:

        async def burning(ctx: SeatContext) -> dict[str, Any]:
            clock.jump(31.0)
            await clock.yield_to_loop()
            return {"orders": 0}

        task = SeatTask(SNIPER, 1.0, burning, clock=clock, rng=make_rng(11), store=store)
        assert await task.run_guarded(_ctx(store, clock)) == "crash"
        assert task.crashes == 1
        assert task.last_ok is False
    finally:
        store.close()


async def test_settle_still_fails_loudly_when_the_order_never_settles() -> None:
    clock = FixtureClock(start=0.0)

    async def never() -> None:
        await clock.sleep(2_000.0)

    with pytest.raises(RuntimeError, match="did not settle on virtual time"):
        await _settle_on_virtual_time(clock, never())
