"""Supervisor work survives a restart as persisted phase nodes, never only in memory."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from pumpgrok.config.settings import ExitsSettings
from pumpgrok.engine.pipeline import BUY
from pumpgrok.execution.paper_adapter.models import CurveSnapshot
from pumpgrok.ledger.store import LedgerStore, recreate_ledger_db
from pumpgrok.replay.clock import FixtureClock, WallClock, format_ts_utc
from pumpgrok.replay.rng import make_rng
from pumpgrok.supervisor.exit_rules import EXIT_HOLD_AFTER, EXIT_RETRY_S, ExitRules
from pumpgrok.supervisor.health import HealthServer
from pumpgrok.supervisor.phase_nodes import read_node, write_node
from pumpgrok.supervisor.scheduler.orders import buy_node
from pumpgrok.supervisor.scheduler.serve import _restore_attempts
from pumpgrok.supervisor.seat_restart import ObserveOnly, RestartPolicy
from pumpgrok.supervisor.seat_task import SeatContext, SeatTask

START = 1_700_000_000.0
MINT = "MintHeld111111111111111111111111111111111111"
CFG = ExitsSettings(
    stop_loss_pct=30.0,
    take_profit_pct=120.0,
    trailing_stop_pct=35.0,
    max_hold_seconds=3600.0,
    stop_loss_poll_seconds=15.0,
)


def _store(path: Path, *, equity: bool = True) -> LedgerStore:
    recreate_ledger_db(path)
    store = LedgerStore(str(path))
    store.set_meta("source", "paper")
    if equity:
        store.set_meta("initial_equity_lamports", "10000000000")
    return store


async def _boom(_ctx: SeatContext) -> None:
    raise RuntimeError("seat broke")


def _seat(store: LedgerStore, clock: FixtureClock, latch: ObserveOnly, seat: str) -> SeatTask:
    return SeatTask(
        seat,
        15.0,
        _boom,
        clock=clock,
        rng=make_rng(3),
        store=store,
        observe_only=latch,
        policy=RestartPolicy(capacity=2),
    )


async def _crash(task: SeatTask, store: LedgerStore, clock: FixtureClock) -> None:
    ctx = SeatContext(seat_id=task.seat_id, clock=clock, rng=make_rng(3), store=store)
    assert await task.run_guarded(ctx) == "crash"
    clock.advance_to(clock.now() + 60.0)


async def test_restart_keeps_the_spent_budget_and_backoff(tmp_path: Path) -> None:
    clock = FixtureClock(start=START)
    store = _store(tmp_path / "ledger.sqlite")
    first = _seat(store, clock, ObserveOnly(), "bot-01-scout")
    await _crash(first, store, clock)
    ctx = SeatContext(seat_id="bot-01-scout", clock=clock, rng=make_rng(3), store=store)
    await first.run_guarded(ctx)

    latch = ObserveOnly()
    restarted = _seat(store, clock, latch, "bot-01-scout")
    assert restarted.not_before == first.not_before
    assert not restarted.is_due(clock.now())
    clock.advance_to(clock.now() + 60.0)
    await _crash(restarted, store, clock)
    assert latch.is_latched("bot-01-scout")
    store.close()


async def test_exit_seat_without_equity_escalates_once_and_keeps_running(tmp_path: Path) -> None:
    clock = FixtureClock(start=START)
    store = _store(tmp_path / "ledger.sqlite", equity=False)
    latch = ObserveOnly()
    task = _seat(store, clock, latch, "bot-06-exit")
    for _ in range(4):
        await _crash(task, store, clock)

    assert latch.is_latched("bot-06-exit")
    assert store.read(types=["HaltSet"], limit=None) == []
    kinds = [row["payload"]["kind"] for row in store.read(types=["Escalation"], limit=None)]
    assert kinds.count("ledger_read_failed") == 1
    store.close()


class _Curves:
    async def curve(self, mint: str) -> CurveSnapshot:
        return CurveSnapshot(mint=mint, s_lamports=50, t_units=1, complete=False, source="rpc")

    def last_open_reserves(self, mint: str) -> None:
        return None


class _Venue:
    def __init__(self, outcome: str) -> None:
        self.outcome = outcome
        self.calls = 0

    async def __call__(self, *_args: object) -> dict[str, Any]:
        self.calls += 1
        if self.outcome == "raise":
            raise RuntimeError("venue down")
        return {"status": self.outcome, "reason": ""}


def _open(store: LedgerStore, clock: FixtureClock) -> None:
    store.append(
        ts_utc=format_ts_utc(clock.now()),
        source="paper",
        correlation_id="test",
        idempotency_key="open-1",
        type="PositionOpened",
        payload={
            "source": "paper",
            "mint": MINT,
            "price_entry": "100",
            "token_units": 1_000,
            "cost_basis_lamports": 100_000,
            "opened_ts_utc": format_ts_utc(clock.now()),
            "ticket_id": "tick-1",
        },
    )


def _rules(store: LedgerStore, clock: FixtureClock, venue: _Venue) -> ExitRules:
    return ExitRules(
        store=store,
        curves=_Curves(),  # type: ignore[arg-type]
        exits=CFG,
        clock=clock,
        place_sell=venue,
    )


def _resume_exit(store: LedgerStore, clock: FixtureClock) -> None:
    store.append(
        ts_utc=format_ts_utc(clock.now()),
        source="paper",
        correlation_id="desk",
        idempotency_key="resume-exit",
        type="JournalNote",
        payload={
            "source": "paper",
            "seat": "bot-06-exit",
            "note_kind": "note",
            "text": "resume bot-06-exit by human:op",
        },
    )


async def test_failing_exit_is_held_across_restart_and_reproposed(tmp_path: Path) -> None:
    clock = FixtureClock(start=START)
    store = _store(tmp_path / "ledger.sqlite")
    _open(store, clock)
    failing = _Venue("raise")
    rules = _rules(store, clock, failing)
    for _ in range(EXIT_HOLD_AFTER + 2):
        await rules.check(clock.now())
    assert failing.calls == EXIT_HOLD_AFTER
    held = [row["payload"]["kind"] for row in store.read(types=["Escalation"], limit=None)]
    assert held == ["exit_held"]

    venue = _Venue("filled")
    restarted = _rules(store, clock, venue)
    await restarted.check(clock.now())
    assert venue.calls == 0
    clock.advance_to(clock.now() + EXIT_RETRY_S)
    await restarted.check(clock.now())
    assert venue.calls == 1
    store.close()


async def test_unknown_sell_stays_held_after_restart_until_a_human_resumes(
    tmp_path: Path,
) -> None:
    clock = FixtureClock(start=START)
    store = _store(tmp_path / "ledger.sqlite")
    _open(store, clock)
    await _rules(store, clock, _Venue("unknown")).check(clock.now())

    venue = _Venue("filled")
    restarted = _rules(store, clock, venue)
    clock.advance_to(clock.now() + 600.0)
    await restarted.check(clock.now())
    assert venue.calls == 0

    _resume_exit(store, clock)
    await restarted.check(clock.now())
    assert venue.calls == 1
    store.close()


async def test_raise_on_unknown_hold_does_not_downgrade_to_active(tmp_path: Path) -> None:
    clock = FixtureClock(start=START)
    store = _store(tmp_path / "ledger.sqlite")
    _open(store, clock)
    rules = _rules(store, clock, _Venue("unknown"))
    await rules.check(clock.now())
    node_id = rules._book.exit_node(MINT)
    held_before = read_node(store, node_id)
    assert held_before is not None
    assert held_before["phase"] == "held"
    assert held_before["resume_at"] is None

    rules._sell_failed(node_id, MINT, "stop_loss", "RuntimeError")
    held_after = read_node(store, node_id)
    assert held_after == held_before

    venue = _Venue("filled")
    restarted = _rules(store, clock, venue)
    clock.advance_to(clock.now() + 600.0)
    await restarted.check(clock.now())
    assert venue.calls == 0

    _resume_exit(store, clock)
    await restarted.check(clock.now())
    assert venue.calls == 1
    store.close()


def test_restore_never_rebuys_a_decided_candidate(tmp_path: Path) -> None:
    store = _store(tmp_path / "ledger.sqlite")
    stamps = {"claimed": START, "passed": START + 10.0, "ahead": START + 100.0}
    candidates = [
        SimpleNamespace(
            verdict=SimpleNamespace(decision=BUY), token=SimpleNamespace(mint=mint), ts=ts
        )
        for mint, ts in stamps.items()
    ]
    write_node(store, buy_node("claimed", START), "active")
    trading = SimpleNamespace(candidates=candidates, attempted=set())

    _restore_attempts(trading, store, START + 50.0)  # type: ignore[arg-type]

    assert trading.attempted == {0, 1}
    for mint, reason in (("claimed", "interrupted"), ("passed", "passed_before_resume")):
        node = read_node(store, buy_node(mint, stamps[mint]))
        assert node == {"phase": "held", "reason": reason}
    store.close()


async def test_health_server_serves_liveness_and_drops_silent_clients(tmp_path: Path) -> None:
    server = HealthServer(
        WallClock(),
        lambda: {"status": "degraded"},
        lambda: False,
        read_timeout_s=0.05,
    )
    port = await server.start()
    try:
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(b"GET /livez HTTP/1.1\r\n\r\n")
        assert (await reader.read()).startswith(b"HTTP/1.1 200")
        writer.close()

        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        assert await asyncio.wait_for(reader.read(), 2.0) == b""
        writer.close()
    finally:
        await server.stop()
