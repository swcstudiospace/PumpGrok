"""OD-04 live paper entries: the exact LivePriceSource composition fills BUYs.

Since OD-04 (approved by human:Ove, 2026-12-01, paper entries only), the
paper adapter composed over the exact :class:`LivePriceSource` admits live
RPC reads: its bound entry policy carries LIVE_RPC provenance, snapshot
checks pass through the paper-entry gate, and a BUY fills with ledger rows
under the ``paper`` source. A policy built without the live grant still
admits nothing. Marks consult the paper-mark gate instead (the owner's
2026-12-13 decision): live marks are admitted only through the same
identity binding, pinned in test_live_paper_marks.py; the supplied-snapshot
and unbound-source pins in test_safe_mark_open_positions.py are unchanged.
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
from pumpgrok.execution.entry_hook import (
    BoundEntryPolicy,
    bound_live_source,
    bound_replay_source,
)
from pumpgrok.execution.paper_adapter import CurveSnapshot, PaperAdapter
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import FixtureClock
from pumpgrok.replay.rng import make_rng
from pumpgrok.replay.sources import FixtureCurveSource
from pumpgrok.risk.engine import RiskEngine
from pumpgrok.tools.onchain.curve_layout import CurveProvenance

from .replay_support import replay_authority, tick

START = 1_795_219_200.0  # epoch of TS
TS = "2026-11-21T00:00:00.000000Z"
EQUITY = 10_000_000_000
MINT = "So11111111111111111111111111111111111111112"
S0 = 42_000_000_000
T0 = 766_428_571_428_571
SIZE = 200_000_000


def _live_source(tmp_path: Path, clock: FixtureClock) -> LivePriceSource:
    health = SourceSupervisor(clock, random.Random(0), path=tmp_path / "cursor.db")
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
    src = _live_source(tmp_path, clock)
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


async def test_live_rpc_buy_fills_with_paper_ledger_rows(tmp_path: Path) -> None:
    adapter, _src, store, clock = _harness(tmp_path)
    fill = await _buy(adapter, clock)
    assert fill.status is FillStatus.FILLED
    assert fill.filled_units > 0
    placed = list(store.read(types=["OrderPlaced"], limit=None))
    assert placed, "a live paper BUY must record an OrderPlaced row"
    assert all(row["payload"]["source"] == "paper" for row in placed)


def test_live_policy_carries_live_rpc_provenance(tmp_path: Path) -> None:
    adapter, src, _store, _clock = _harness(tmp_path)
    policy = adapter._entry_policy
    assert isinstance(policy, BoundEntryPolicy)
    assert policy.provenance is CurveProvenance.LIVE_RPC
    assert bound_live_source(policy) is src
    assert bound_replay_source(policy) is None
    rpc_snapshot = CurveSnapshot(mint=MINT, s_lamports=S0, t_units=T0, source="rpc")
    assert policy.check_snapshot(rpc_snapshot) is None
    fixture_snapshot = CurveSnapshot(mint=MINT, s_lamports=S0, t_units=T0, source="fixture")
    assert policy.check_snapshot(fixture_snapshot) is not None


def test_plain_policy_admits_nothing(tmp_path: Path) -> None:
    clock = FixtureClock(START)
    src = _live_source(tmp_path, clock)
    policy = BoundEntryPolicy(src, supported=(LivePriceSource,))
    assert policy.provenance is CurveProvenance.UNKNOWN
    snapshot = CurveSnapshot(mint=MINT, s_lamports=S0, t_units=T0, source="rpc")
    assert policy.check_snapshot(snapshot) is not None


def test_policy_refuses_replay_token_and_live_grant_together(tmp_path: Path) -> None:
    clock = FixtureClock(START)
    replay = replay_authority(tmp_path, clock, [tick(START, MINT, S0, T0)])
    with pytest.raises(ValueError):
        BoundEntryPolicy(replay.curves, supported=(FixtureCurveSource,), replay=replay, live=True)
