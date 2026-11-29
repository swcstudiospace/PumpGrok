"""RSK-06 bypass guards (criterion 17 guard half): only the registry live path can sign.

The paper and replay adapters fill without any signer involvement, the
refusing stub is the only live symbol and it refuses every method, the live
package does not re-export the stub, and the signer client is referenced only
from inside the live package.
"""

from __future__ import annotations

import asyncio
import random
from pathlib import Path
from types import SimpleNamespace

import pytest

from pumpgrok.core.adapter import OrderRequest
from pumpgrok.core.errors import LiveGateError
from pumpgrok.core.ids import IdFactory
from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.execution import build_paper_adapter
from pumpgrok.execution.live.live_adapter import LiveAdapterStub
from pumpgrok.execution.live.live_gate import LiveGate
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import FixtureClock
from pumpgrok.replay.rng import make_rng
from pumpgrok.risk.engine import RiskEngine

_START = 1_792_540_800.0
_MINT = "So11111111111111111111111111111111111111112"
_TICKET = "SOL-20260201-001"
_S0 = 42_000_000_000
_T0 = 764_000_000_000_000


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
        exit_reason="stop_loss",
    )


async def _place(
    adapter: object, clock: FixtureClock, request: OrderRequest, *, seat: str
) -> object:
    task = asyncio.create_task(
        adapter.place(request, seat=seat, correlation_id="test")  # type: ignore[attr-defined]
    )
    for _ in range(400):
        if task.done():
            break
        clock.advance_to(clock.now() + 1.0)
        await asyncio.sleep(0)
    return await task


def test_replay_sell_fill_carries_no_live_trace(tmp_path: Path) -> None:
    """Replay exits fill through the desk with no live row and no live approval."""
    import sys  # noqa: PLC0415 - sys.path must be extended before the local test-support import below

    sys.path.insert(0, "tests/execution")
    from replay_support import replay_authority, tick  # noqa: PLC0415 - local test-support import requires the sys.path insert above

    clock = FixtureClock(start=_START)
    store = LedgerStore(tmp_path / "ledger.sqlite")
    store.set_meta("initial_equity_lamports", "10000000000")
    store.set_meta("source", "replay")
    ids = IdFactory(clock, make_rng(7))
    try:
        engine = RiskEngine(
            store=store,
            budget=RiskBudget(),
            ids=IdFactory(clock, random.Random(7)),
            clock=clock,
            autonomy="autonomous-paper",
            get_reserves=lambda _mint: (_S0, _T0),
        )
        replay = replay_authority(tmp_path, clock, [tick(_START, _MINT, _S0, _T0)])
        adapter = build_paper_adapter(
            SimpleNamespace(),
            store=store,
            risk=engine,
            ids=ids,
            clock=clock,
            rng=make_rng(7),
            replay=replay,
            source="replay",
            p_drop=0.0,
        )
        buy = OrderRequest(
            ticket_id=_TICKET,
            mint=_MINT,
            side="buy",
            decision_id=ids.ulid(),
            size_lamports=200_000_000,
            max_slippage_bps=50,
            approval_id=f"apr-{ids.ulid()}",
            correlation_id="test",
        )
        buy_fill = asyncio.run(_place(adapter, clock, buy, seat="bot-04-sniper"))
        assert buy_fill is not None
        fill = asyncio.run(_place(adapter, clock, _sell(ids), seat="bot-06-exit"))
        assert fill is not None
        kinds = [event["type"] for event in store.read(limit=None)]
        assert "OrderPlaced" in kinds
        assert "LiveWriteAttempted" not in kinds
        live_approvals = [
            event
            for event in store.read(limit=None)
            if event["type"] == "ApprovalRecorded"
            and isinstance(event.get("payload"), dict)
            and event["payload"].get("kind") == "autonomous_live"
        ]
        assert live_approvals == []
    finally:
        store.close()


def test_live_stub_methods_all_refuse(tmp_path: Path) -> None:
    """Every stub method raises: no method can produce a signer-bound frame."""
    clock = FixtureClock(start=_START)
    ids = IdFactory(clock, random.Random(11))
    store = LedgerStore(tmp_path / "ledger.sqlite")
    try:
        gate = LiveGate(mode="live", environ={}, root=tmp_path)
        stub = LiveAdapterStub(gate=gate, ledger=store, clock=clock, ids=ids)
        with pytest.raises(LiveGateError):
            asyncio.run(stub.quote(_MINT, _MINT, 1_000, 50))
        with pytest.raises(LiveGateError):
            asyncio.run(stub.cancel("o", "t", "d"))
        with pytest.raises(LiveGateError):
            asyncio.run(stub.positions())
        with pytest.raises(LiveGateError):
            stub.cash_lamports()
    finally:
        store.close()


def test_live_package_does_not_export_the_stub() -> None:
    """LIV-01: the refusing adapter is imported from its submodule only."""
    import pumpgrok.execution.live as live_package  # noqa: PLC0415 - package attribute probe must run at call time, not import time

    assert not hasattr(live_package, "LiveAdapterStub")
    assert not hasattr(live_package, "LiveAdapter")


def test_signer_client_referenced_only_from_live_package() -> None:
    """The signer client is named only inside execution/live: no bypass import."""
    root = Path(__file__).resolve().parents[2] / "src" / "pumpgrok"
    offenders = sorted(
        str(path.relative_to(root))
        for path in root.rglob("*.py")
        if "__pycache__" not in path.parts
        and "execution/live" not in path.relative_to(root).as_posix()
        and "SignerClient" in path.read_text(encoding="utf-8")
    )
    assert offenders == []
