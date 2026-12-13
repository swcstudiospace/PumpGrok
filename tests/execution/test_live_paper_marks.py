"""Paper marks from live RPC reads: the bound LivePriceSource marks held positions.

Under the owner's paper-mark decision (human:Ove, 2026-12-13, the mark-side
analogue of OD-04), the paper adapter composed over the exact
:class:`LivePriceSource` admits live RPC reads for marks through the
paper-mark gate: a held position receives MarkToMarket rows priced from the
live curve, so exit rules evaluate on fresh prices and the risk engine's
data_stale step stops refusing every later buy. Provenance is identity-bound:
only reads from the source object the adapter's entry policy is bound to
carry LIVE_RPC; an rpc label from any other source establishes nothing.
Supplied snapshots and unbound sources stay refused (pinned in
test_safe_mark_open_positions.py, unchanged).
"""

from __future__ import annotations

import asyncio
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pumpgrok.core.adapter import Fill, FillStatus, OrderRequest, Side
from pumpgrok.core.ids import IdFactory
from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.datafeed.events import CurveObservation
from pumpgrok.datafeed.price import LivePriceSource
from pumpgrok.events.sources import SourceSupervisor
from pumpgrok.execution import build_paper_adapter
from pumpgrok.execution.curve_math import sell_out
from pumpgrok.execution.deposits import open_deposits
from pumpgrok.execution.fees import FeeModel
from pumpgrok.execution.paper_adapter import CurveSnapshot, PaperAdapter
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import FixtureClock
from pumpgrok.replay.rng import make_rng
from pumpgrok.risk.engine import RiskEngine
from pumpgrok.tools.onchain.curve_layout import CurveProvenance

START = 1_795_219_200.0  # epoch of TS
TS = "2026-11-21T00:00:00.000000Z"
EQUITY = 10_000_000_000
MINT = "So11111111111111111111111111111111111111112"
S0 = 42_000_000_000
T0 = 766_428_571_428_571
SIZE = 200_000_000


def _live_source(tmp_path: Path, clock: FixtureClock, name: str) -> LivePriceSource:
    health = SourceSupervisor(clock, random.Random(0), path=tmp_path / name)
    health.note_frame()
    src = LivePriceSource(clock=clock, health=health, max_age_s=3600.0, max_observations=4)
    src.observe(
        CurveObservation(
            mint=MINT, ts_utc=TS, s_lamports=S0, t_units=T0, complete=False, source="rpc"
        )
    )
    return src


def _harness(tmp_path: Path) -> tuple[PaperAdapter, LivePriceSource, LedgerStore, FixtureClock]:
    clock = FixtureClock(START)
    store = LedgerStore(str(tmp_path / "ledger.sqlite"))
    store.set_meta("initial_equity_lamports", str(EQUITY))
    store.set_meta("source", "paper")
    engine = RiskEngine(
        store=store,
        budget=RiskBudget(),
        ids=IdFactory(clock, random.Random(9)),
        clock=clock,
        autonomy="autonomous-paper",  # type: ignore[arg-type]
        get_reserves=lambda _mint: (S0, T0),
    )
    src = _live_source(tmp_path, clock, "cursor.db")
    adapter = build_paper_adapter(
        object(),
        store=store,
        risk=engine,
        ids=IdFactory(clock, make_rng(9)),
        clock=clock,
        rng=make_rng(9),
        live_source=src,
        source="paper",
    )
    return adapter, src, store, clock


async def _buy(adapter: PaperAdapter, clock: FixtureClock) -> Fill:
    request = OrderRequest(
        ticket_id="SOL-20261121-001",
        mint=MINT,
        side=Side.BUY,
        decision_id=adapter._ids.ulid(),
        size_lamports=SIZE,
        max_slippage_bps=100,
        approval_id=f"apr-{adapter._ids.ulid()}",
        correlation_id="test",
    )
    task = asyncio.create_task(adapter.place(request, seat="bot-04-sniper", correlation_id="test"))
    for _ in range(400):
        if task.done():
            break
        clock.advance_to(clock.now() + 1.0)
        await asyncio.sleep(0)
    return await task


def _mark_rows(store: LedgerStore) -> list[dict]:
    return list(store.read(types=["MarkToMarket"], limit=None))


async def test_live_rpc_mark_written_for_held_position(tmp_path: Path) -> None:
    adapter, _src, store, clock = _harness(tmp_path)
    fill = await _buy(adapter, clock)
    assert fill.status is FillStatus.FILLED
    assert _mark_rows(store) == [], "the fill itself writes no mark"

    row = await adapter.mark_open_positions()

    assert row is not None
    rows = _mark_rows(store)
    assert len(rows) == 1
    gross = sell_out(S0, T0, fill.filled_units)
    expected = gross - FeeModel().venue_fee(gross) + open_deposits(store).get(MINT, 0)
    state = adapter._fold_state()
    assert state.positions[MINT].last_mtm_lamports == expected


async def test_live_rpc_single_mark_written(tmp_path: Path) -> None:
    adapter, _src, store, clock = _harness(tmp_path)
    fill = await _buy(adapter, clock)
    assert fill.status is FillStatus.FILLED

    row = await adapter.mark_to_market(MINT)

    assert row is not None
    assert len(_mark_rows(store)) == 1


def test_mark_provenance_is_identity_bound(tmp_path: Path) -> None:
    adapter, src, _store, clock = _harness(tmp_path)
    other = _live_source(tmp_path, clock, "other-cursor.db")
    rpc_snapshot = CurveSnapshot(mint=MINT, s_lamports=S0, t_units=T0, source="rpc", ts=START)
    fixture_snapshot = CurveSnapshot(
        mint=MINT, s_lamports=S0, t_units=T0, source="fixture", ts=START
    )
    assert adapter._provenance(src, rpc_snapshot) is CurveProvenance.LIVE_RPC
    assert adapter._provenance(other, rpc_snapshot) is CurveProvenance.UNKNOWN
    assert adapter._provenance(None, rpc_snapshot) is CurveProvenance.UNKNOWN
    assert adapter._provenance(src, fixture_snapshot) is CurveProvenance.UNKNOWN


async def test_replaced_price_source_marks_nothing(tmp_path: Path) -> None:
    adapter, _src, store, clock = _harness(tmp_path)
    fill = await _buy(adapter, clock)
    assert fill.status is FillStatus.FILLED
    adapter._price = _live_source(tmp_path, clock, "other-cursor.db")

    assert await adapter.mark_open_positions() is None
    assert _mark_rows(store) == []


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__]))
