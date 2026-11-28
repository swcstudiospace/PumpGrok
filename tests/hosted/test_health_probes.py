"""HOST-03: /livez and /readyz probes per D-09."""

from __future__ import annotations

import asyncio
import json
import urllib.request

from pumpgrok.replay.clock import FixtureClock
from pumpgrok.supervisor.health_server import HostedHealthServer


def _fetch(port: int, path: str) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8")


class _Tick:
    """Mutable per-tick state behind the status/readiness callbacks."""

    def __init__(self) -> None:
        self.status = {"halted": False, "ledger_status": "CONSISTENT"}
        self.ready = True
        self.live = True

    def get_status(self) -> dict:
        return dict(self.status)

    def is_ready(self) -> bool:
        return self.ready

    def is_live(self) -> bool:
        return self.live


async def _with_server(tick: _Tick, paths: list[str]) -> list[tuple[int, dict]]:
    """Serve one tick and fetch each path; the server never outlives its loop."""
    clock = FixtureClock(start=1_700_000_000.0)
    server = HostedHealthServer(clock, tick.get_status, tick.is_ready, live=tick.is_live)
    port = await server.start("127.0.0.1", 0)
    try:
        out = []
        for path in paths:
            code, raw = await asyncio.to_thread(_fetch, port, path)
            out.append((code, json.loads(raw)))
        return out
    finally:
        await server.stop()


async def _flip() -> tuple[tuple[int, dict], tuple[int, dict]]:
    """Fetch /readyz, fail the tick, fetch again on the same server."""
    tick = _Tick()
    clock = FixtureClock(start=1_700_000_000.0)
    server = HostedHealthServer(clock, tick.get_status, tick.is_ready, live=tick.is_live)
    port = await server.start("127.0.0.1", 0)
    try:
        first = await asyncio.to_thread(_fetch, port, "/readyz")
        tick.ready = False
        tick.status = {"halted": False, "ledger_status": "INCONSISTENT"}
        second = await asyncio.to_thread(_fetch, port, "/readyz")
        return (first[0], json.loads(first[1])), (second[0], json.loads(second[1]))
    finally:
        await server.stop()


def test_livez_200_while_loop_runs() -> None:
    [(code, _)] = asyncio.run(_with_server(_Tick(), ["/livez"]))
    assert code == 200


def test_livez_200_under_halt_and_kill() -> None:
    for status in (
        {"halted": True, "ledger_status": "CONSISTENT"},
        {"halted": False, "ledger_status": "CONSISTENT", "kill_switch": True},
        {"halted": True, "ledger_status": "INCONSISTENT", "kill_switch": True},
    ):
        tick = _Tick()
        tick.status = status
        [(code, body)] = asyncio.run(_with_server(tick, ["/livez"]))
        assert code == 200, status
        assert body["halted"] is bool(status.get("halted", False)), status
        assert body["live"] is True


def test_readyz_503_on_failed_verification() -> None:
    tick = _Tick()
    tick.ready = False
    tick.status = {"halted": False, "ledger_status": "INCONSISTENT"}
    [(code, body)] = asyncio.run(_with_server(tick, ["/readyz"]))
    assert code == 503
    assert body["ready"] is False


def test_readyz_follows_tick_not_constant() -> None:
    (first_code, _), (second_code, second_body) = asyncio.run(_flip())
    assert first_code == 200
    assert second_code == 503
    assert second_body["ledger_status"] == "INCONSISTENT"
