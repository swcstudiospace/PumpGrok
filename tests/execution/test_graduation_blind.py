"""Graduation, blind flatten, R65 probe record, fail-closed gate (PAPER-005).

A BUY on a complete curve rejects with post_graduation_no_reserves. Curve
completion force-closes the open position at the last pre-graduation
sell_out with reason graduated, a frozen mark, and an Escalation. A 300
virtual-second silence without a price force-closes at last_good with
reason blind_flatten and an Escalation. While the bonding-curve layout
fixture is ASSUMED, RPC-derived entries refuse with data_unavailable.

Every BUY here fills (or refuses) through a verify_replay token: the curve
source is the verified dataset's, composed by build_paper_adapter.
"""

from __future__ import annotations

import asyncio
import json
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pumpgrok.core.adapter import Fill, OrderRequest, Side
from pumpgrok.core.ids import IdFactory
from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.execution import build_paper_adapter
from pumpgrok.execution.curve_math import sell_out
from pumpgrok.execution.fees import PAPER_DEFAULT_FEE_MODEL, FeeModel
from pumpgrok.execution.paper_adapter import CurveSnapshot, OrderRejectedError, PaperAdapter
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import FixtureClock
from pumpgrok.replay.rng import make_rng
from pumpgrok.risk.engine import RiskEngine
from pumpgrok.tools.onchain.curve_layout import (
    LAYOUT_STATUS,
    CurveProvenance,
    rpc_curve_price_allowed,
)

from .replay_support import replay_authority, tick

START = 1_769_900_000.0
EQUITY = 10_000_000_000
MINT = "So11111111111111111111111111111111111111112"
S0 = 42_000_000_000
T0 = 766_428_571_428_571
SIZE = 200_000_000


def _harness(tmp_path: Path, *, complete: bool = False) -> tuple[PaperAdapter, FixtureClock]:
    """Replay-bound adapter over one verified tick of S0/T0 at START."""
    clock = FixtureClock(START)
    store = LedgerStore(str(tmp_path / "ledger.sqlite"))
    store.set_meta("initial_equity_lamports", str(EQUITY))
    store.set_meta("source", "replay")
    ids = IdFactory(clock, make_rng(9))
    engine = RiskEngine(
        store=store,
        budget=RiskBudget(),
        ids=IdFactory(clock, random.Random(9)),
        clock=clock,
        autonomy="autonomous-paper",  # type: ignore[arg-type]
        get_reserves=lambda _mint: (S0, T0),
    )
    replay = replay_authority(tmp_path, clock, [tick(START, MINT, S0, T0, complete=complete)])
    adapter = build_paper_adapter(
        object(),
        store=store,
        risk=engine,
        ids=ids,
        clock=clock,
        rng=make_rng(9),
        replay=replay,
        source="replay",
    )
    return adapter, clock


async def _buy(adapter: PaperAdapter, clock: FixtureClock, ticket: str) -> Fill:
    request = OrderRequest(
        ticket_id=ticket,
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


async def test_graduated_buy_is_rejected(tmp_path: Path) -> None:
    adapter, clock = _harness(tmp_path, complete=True)
    request = OrderRequest(
        ticket_id="SOL-20260201-010",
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
    with pytest.raises(OrderRejectedError) as exc_info:
        await task
    assert exc_info.value.reason == "post_graduation_no_reserves"
    kinds = [e["type"] for e in adapter._store.read(limit=None)]
    assert "FillRecorded" not in kinds
    assert "OrderPlaced" not in kinds


async def test_graduation_close_uses_last_pre_graduation_sell_out(tmp_path: Path) -> None:
    adapter, clock = _harness(tmp_path)
    fill = await _buy(adapter, clock, "SOL-20260201-011")
    units = fill.filled_units
    closed = await adapter.close_on_graduation(MINT, last_s=S0, last_t=T0)
    assert closed is not None
    fees = FeeModel()
    gross = sell_out(S0, T0, units)
    expected = gross - fees.venue_fee(gross) - fees.network_cost()
    body = json.loads(str(closed["payload_json"]))
    assert body["reason"] == "graduated"
    assert body["proceeds_lamports"] == expected
    assert adapter.frozen_mark(MINT) == expected
    rows = adapter._store.read(limit=None)
    escalations = [e for e in rows if e["type"] == "Escalation"]
    assert len(escalations) == 1
    detail = escalations[0]["payload"]
    assert isinstance(detail, dict)
    assert detail["kind"] == "graduated"
    assert "frozen=true" in str(detail["detail"])


async def test_graduation_close_without_position_is_noop(tmp_path: Path) -> None:
    adapter, _clock = _harness(tmp_path)
    assert await adapter.close_on_graduation(MINT, last_s=S0, last_t=T0) is None
    assert adapter._store.read(limit=None) == []


async def test_blind_timeout_closes_at_last_good(tmp_path: Path) -> None:
    adapter, clock = _harness(tmp_path)
    fill = await _buy(adapter, clock, "SOL-20260201-012")
    assert fill.filled_units > 0
    marked = await adapter.mark_to_market(MINT, correlation_id="test")
    assert marked is not None
    mark_body = json.loads(str(marked["payload_json"]))
    last_good = int(mark_body["equity_lamports"]) - int(mark_body["cash_lamports"])
    clock.advance_to(clock.now() + 301.0)
    closed = await adapter.check_blind(MINT, correlation_id="test")
    assert closed is not None
    body = json.loads(str(closed["payload_json"]))
    assert body["reason"] == "blind_flatten"
    assert body["proceeds_lamports"] == last_good - FeeModel().network_cost()
    assert adapter.frozen_mark(MINT) == last_good - FeeModel().network_cost()
    kinds = [e["type"] for e in adapter._store.read(limit=None)]
    assert "Escalation" in kinds


async def test_blind_before_timeout_keeps_position(tmp_path: Path) -> None:
    adapter, clock = _harness(tmp_path)
    await _buy(adapter, clock, "SOL-20260201-013")
    # The blind window runs from the last recorded price: the tick at START, not the fill.
    clock.advance_to(START + 299.0)
    assert await adapter.check_blind(MINT, correlation_id="test") is None


async def test_mark_to_market_values_liquidation_every_60s(tmp_path: Path) -> None:
    adapter, clock = _harness(tmp_path)
    fill = await _buy(adapter, clock, "SOL-20260201-014")
    clock.advance_to(clock.now() + 60.0)
    row = await adapter.mark_to_market(MINT, correlation_id="test")
    assert row is not None
    body = json.loads(str(row["payload_json"]))
    fees = FeeModel()
    gross = sell_out(S0, T0, fill.filled_units)
    # The mark is market value: the sale net of the venue fee, plus the first buy's ATA deposit.
    deposit = PAPER_DEFAULT_FEE_MODEL.ata_deposit_term(first_buy=True)
    market = gross - fees.venue_fee(gross) + deposit
    assert body["equity_lamports"] - body["cash_lamports"] == market
    marks = json.loads(str(body["prices_json"]))
    assert marks[MINT]["source"] == "curve"


class _RpcSource:
    """Unbound injected source whose reads are labelled rpc: no replay authority."""

    async def curve(self, mint: str) -> CurveSnapshot | None:
        return CurveSnapshot(mint=mint, s_lamports=S0, t_units=T0, source="rpc")


async def test_assumed_layout_refuses_rpc_entries(tmp_path: Path) -> None:
    assert LAYOUT_STATUS == "VERIFIED"
    assert rpc_curve_price_allowed(curve_source="rpc", provenance=CurveProvenance.LIVE_RPC) is False
    assert (
        rpc_curve_price_allowed(
            curve_source="fixture", provenance=CurveProvenance.UNVERIFIED_FIXTURE
        )
        is False
    )
    assert (
        rpc_curve_price_allowed(curve_source="fixture", provenance=CurveProvenance.VERIFIED_REPLAY)
        is True
    )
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
    adapter = PaperAdapter(
        store=store,
        risk=engine,
        ids=IdFactory(clock, make_rng(9)),
        clock=clock,
        rng=make_rng(9),
        price_source=_RpcSource(),
    )
    request = OrderRequest(
        ticket_id="SOL-20260201-015",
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
    with pytest.raises(OrderRejectedError) as exc_info:
        await task
    assert exc_info.value.reason == "data_unavailable"
    kinds = [e["type"] for e in adapter._store.read(limit=None)]
    assert "OrderPlaced" not in kinds
    assert "FillRecorded" not in kinds


def test_layout_fixture_matches_code_status() -> None:
    fixture = Path("tests/fixtures/rpc/bonding_curve/layout.json")
    record = json.loads(fixture.read_text(encoding="utf-8"))
    # The probe record was reviewed and promoted to VERIFIED by human:Ove (f4e09a0);
    # it must track LAYOUT_STATUS.
    assert record["layout_status"] == "VERIFIED"
    assert LAYOUT_STATUS == "VERIFIED"
    assert "probe_error" in record


async def test_blind_close_survives_restart_without_a_mark(tmp_path: Path) -> None:
    adapter, clock = _harness(tmp_path)
    fill = await _buy(adapter, clock, "SOL-20260201-016")
    assert fill.filled_units > 0
    # No mark is ever written. A fresh adapter over the same store has
    # empty in-memory caches, so the blind deadline and the last-good
    # value must come from the ledger's own fill row.
    fill_row = next(e for e in adapter._store.read(limit=None) if e["type"] == "FillRecorded")
    after_s = int(fill_row["payload"]["curve_after_s"])
    after_t = int(fill_row["payload"]["curve_after_t"])
    restarted = PaperAdapter(
        store=adapter._store,
        risk=adapter._risk,
        ids=adapter._ids,
        clock=clock,
        rng=make_rng(9),
        source="replay",
    )
    clock.advance_to(clock.now() + 298.0)
    assert await restarted.check_blind(MINT, correlation_id="test") is None
    clock.advance_to(clock.now() + 5.0)
    closed = await restarted.check_blind(MINT, correlation_id="test")
    assert closed is not None
    body = json.loads(str(closed["payload_json"]))
    assert body["reason"] == "blind_flatten"
    gross = sell_out(after_s, after_t, fill.filled_units)
    expected = gross - FeeModel().venue_fee(gross) - FeeModel().network_cost()
    assert body["proceeds_lamports"] == expected


class _FreshSource:
    """Reads carry the current clock time until the source goes silent."""

    def __init__(self, clock: FixtureClock) -> None:
        self._clock = clock
        self.silent = False

    async def curve(self, mint: str) -> CurveSnapshot | None:
        if self.silent:
            return None
        return CurveSnapshot(
            mint=mint, s_lamports=S0, t_units=T0, source="rpc", ts=self._clock.now()
        )


async def test_blind_read_through_keeps_position_while_mint_ticks(tmp_path: Path) -> None:
    adapter, clock = _harness(tmp_path)
    fill = await _buy(adapter, clock, "SOL-20260201-017")
    assert fill.filled_units > 0
    source = _FreshSource(clock)
    watcher = PaperAdapter(
        store=adapter._store,
        risk=adapter._risk,
        ids=adapter._ids,
        clock=clock,
        rng=make_rng(9),
        price_source=source,
        source="replay",
    )
    # Past the blind window since the fill, but the mint still prices:
    # a current read is a price, so the position is not blind.
    clock.advance_to(clock.now() + 301.0)
    assert await watcher.check_blind(MINT, correlation_id="test") is None
    # Once the mint goes silent for a full blind window, it closes --
    # valued from the reserves the read-through recorded, not the fill's.
    source.silent = True
    clock.advance_to(clock.now() + 301.0)
    closed = await watcher.check_blind(MINT, correlation_id="test")
    assert closed is not None
    body = json.loads(str(closed["payload_json"]))
    assert body["reason"] == "blind_flatten"
    gross = sell_out(S0, T0, fill.filled_units)
    assert body["proceeds_lamports"] == (
        gross - FeeModel().venue_fee(gross) - FeeModel().network_cost()
    )


class _RaisingSource:
    async def curve(self, mint: str) -> CurveSnapshot | None:
        raise RuntimeError("read failed")


class _WrongMintSource:
    async def curve(self, mint: str) -> CurveSnapshot | None:
        return CurveSnapshot(
            mint="WrongMint1111111111111111111111111111111111",
            s_lamports=S0,
            t_units=T0,
            source="rpc",
            ts=None,
        )


async def test_blind_close_when_read_fails_or_answers_another_mint(tmp_path: Path) -> None:
    # A read that raises, and a read that answers for a different mint,
    # are both no price at all: the fill-derived deadline still closes.
    for source in (_RaisingSource(), _WrongMintSource()):
        adapter, clock = _harness(tmp_path / type(source).__name__)
        fill = await _buy(adapter, clock, "SOL-20260201-018")
        assert fill.filled_units > 0
        watcher = PaperAdapter(
            store=adapter._store,
            risk=adapter._risk,
            ids=adapter._ids,
            clock=clock,
            rng=make_rng(9),
            price_source=source,
            source="replay",
        )
        clock.advance_to(clock.now() + 301.0)
        closed = await watcher.check_blind(MINT, correlation_id="test")
        assert closed is not None
        assert json.loads(str(closed["payload_json"]))["reason"] == "blind_flatten"


async def test_blind_read_without_a_stamp_counts_as_current(tmp_path: Path) -> None:
    adapter, clock = _harness(tmp_path)
    fill = await _buy(adapter, clock, "SOL-20260201-019")
    assert fill.filled_units > 0

    class _UnstampedSource:
        async def curve(self, mint: str) -> CurveSnapshot | None:
            return CurveSnapshot(mint=mint, s_lamports=S0, t_units=T0, source="rpc", ts=None)

    watcher = PaperAdapter(
        store=adapter._store,
        risk=adapter._risk,
        ids=adapter._ids,
        clock=clock,
        rng=make_rng(9),
        price_source=_UnstampedSource(),
        source="replay",
    )
    clock.advance_to(clock.now() + 301.0)
    assert await watcher.check_blind(MINT, correlation_id="test") is None
