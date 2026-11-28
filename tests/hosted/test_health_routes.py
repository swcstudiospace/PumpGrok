"""HOST-05: only /livez, /readyz, /metrics; everything else 404 empty."""

from __future__ import annotations

import asyncio
import urllib.request

from pumpgrok.replay.clock import FixtureClock
from pumpgrok.supervisor.health_server import HostedHealthServer


def _fetch(port: int, path: str) -> tuple[int, bytes]:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


async def _run() -> dict[str, tuple[int, bytes]]:
    clock = FixtureClock(start=1_700_000_000.0)
    server = HostedHealthServer(
        clock,
        lambda: {"halted": False, "ledger_status": "CONSISTENT"},
        lambda: True,
    )
    port = await server.start("127.0.0.1", 0)
    try:
        out = {}
        for path in ("/livez", "/readyz", "/metrics", "/healthz", "/nope"):
            out[path] = await asyncio.to_thread(_fetch, port, path)
        return out
    finally:
        await server.stop()


def test_three_routes_exist() -> None:
    routes = asyncio.run(_run())
    assert routes["/livez"][0] == 200
    assert routes["/readyz"][0] == 200
    # /metrics answers (503 stub body, never 404) while no exporter is wired.
    assert routes["/metrics"][0] != 404


def test_healthz_removed() -> None:
    routes = asyncio.run(_run())
    assert routes["/healthz"][0] == 404
    assert routes["/healthz"][1] == b""


def test_unknown_path_404_empty_body() -> None:
    routes = asyncio.run(_run())
    assert routes["/nope"][0] == 404
    assert routes["/nope"][1] == b""
