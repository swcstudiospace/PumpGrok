"""health.json event, strategy, promotion, performance and live sections (OBS-02 D-03)."""

from __future__ import annotations

import inspect
from pathlib import Path
from typing import Any

import pumpgrok.supervisor.health as mod
from pumpgrok.ledger.store import LedgerStore, recreate_ledger_db
from pumpgrok.replay.clock import FixtureClock
from pumpgrok.replay.rng import make_rng
from pumpgrok.supervisor.health import build_status
from pumpgrok.supervisor.scheduler import ROSTER, Supervisor
from pumpgrok.supervisor.seat_task import SeatContext


def _base() -> dict:
    return build_status(
        mode="paper",
        autonomy_level="supervised",
        ledger_status="CONSISTENT",
        ledger_source="replay",
        kill_switch=False,
        seats={},
        uptime_s=1.0,
    )


def test_health_has_event_strategy_promotion_sections() -> None:
    body = _base()
    assert "events" in body
    assert body["events"] == {"depth": 0, "sources": {}, "dlq": 0}
    assert "strategies" in body
    assert body["strategies"] == {}
    assert "promotion" in body
    assert body["promotion"] == {"stages": {}, "recent": []}


def test_health_sections_carry_values() -> None:
    body = build_status(
        mode="paper",
        autonomy_level="supervised",
        ledger_status="CONSISTENT",
        ledger_source="replay",
        kill_switch=False,
        seats={},
        uptime_s=1.0,
        events={"depth": 5, "sources": {"feed": "live"}, "dlq": 2},
        strategies={"s1": {"stage": "PAPER", "slice": "ok"}},
        promotion={"stages": {"PAPER": 1}, "recent": ["s1->PAPER"]},
    )
    assert body["events"]["depth"] == 5
    assert body["events"]["sources"]["feed"] == "live"
    assert body["events"]["dlq"] == 2
    assert body["strategies"]["s1"]["stage"] == "PAPER"
    assert body["promotion"]["stages"]["PAPER"] == 1


def test_existing_fields_unchanged() -> None:
    body = _base()
    assert body["status"] == "ok"
    assert body["ledger_status"] == "CONSISTENT"
    assert body["ledger_source"] == "replay"
    assert body["kill_switch"] is False


def test_no_skipped() -> None:
    # Zero-skip rule: this module must not contain a skip marker.
    src = inspect.getsource(mod)
    assert "pytest.skip" not in src
    assert "pytest.mark.skip" not in src


def test_health_has_performance_live_defaults() -> None:
    body = _base()
    assert "performance" in body
    assert body["performance"] == {}
    assert "live" in body
    assert body["live"] == {"refused": True, "reason": "live-gate"}


def test_health_new_sections_carry_values() -> None:
    body = build_status(
        mode="paper",
        autonomy_level="supervised",
        ledger_status="CONSISTENT",
        ledger_source="replay",
        kill_switch=False,
        seats={},
        uptime_s=1.0,
        performance={"p95_s": 1.25, "seats": {"bot-01-scout": 0.5}},
        live={"refused": False, "reason": "admitted"},
    )
    assert body["performance"]["p95_s"] == 1.25
    assert body["performance"]["seats"]["bot-01-scout"] == 0.5
    assert body["live"] == {"refused": False, "reason": "admitted"}


async def _ok(ctx: SeatContext) -> dict[str, Any]:
    return {"ok": True}


def _supervisor(tmp_path: Path) -> Supervisor:
    path = tmp_path / "ledger.sqlite"
    recreate_ledger_db(path)
    store = LedgerStore(str(path))
    store.set_meta("initial_equity_lamports", "10000000000")
    clock = FixtureClock(start=100.0)
    supervisor = Supervisor(
        store=store, clock=clock, rng=make_rng(13), cycles=dict.fromkeys(ROSTER, _ok)
    )
    return supervisor


def test_health_status_serves_all_five_sections(tmp_path: Path) -> None:
    supervisor = _supervisor(tmp_path)
    try:
        body = supervisor.health_status()
        assert body["events"] == {"depth": 0, "sources": {}, "dlq": 0}
        assert body["strategies"] == {}
        assert body["promotion"] == {"stages": {}, "recent": []}
        assert body["performance"] == {}
        assert body["live"] == {"refused": True, "reason": "live-gate"}
    finally:
        supervisor._store.close()


def test_health_status_carries_attached_sources(tmp_path: Path) -> None:
    supervisor = _supervisor(tmp_path)
    try:
        supervisor._event_bus = {"depth": 3, "sources": {"feed": "live"}, "dlq": 1}
        assert supervisor.health_status()["events"]["depth"] == 3
        supervisor._event_bus = None
        supervisor._strategies = {"s1": {"stage": "PAPER"}}
        assert supervisor.health_status()["strategies"] == {"s1": {"stage": "PAPER"}}
        supervisor._strategies = None
        supervisor._promotion = {"stages": {"PAPER": 2}, "recent": ["s1->PAPER"]}
        assert supervisor.health_status()["promotion"]["stages"] == {"PAPER": 2}
        supervisor._promotion = None
        supervisor._performance = {"p95_s": 0.75}
        assert supervisor.health_status()["performance"] == {"p95_s": 0.75}
        supervisor._performance = None
        supervisor._live_gate = {"refused": False, "reason": "admitted"}
        assert supervisor.health_status()["live"] == {"refused": False, "reason": "admitted"}
    finally:
        supervisor._store.close()


def test_health_status_falls_back_on_unreadable_source(tmp_path: Path) -> None:
    supervisor = _supervisor(tmp_path)
    try:

        class _Exploding:
            @property
            def depth(self) -> int:
                raise RuntimeError("bus unreadable")

        supervisor._event_bus = _Exploding()
        body = supervisor.health_status()
        assert body["events"] == {"depth": 0, "sources": {}, "dlq": 0}
        assert body["performance"] == {}
        assert body["live"] == {"refused": True, "reason": "live-gate"}
    finally:
        supervisor._store.close()
