"""Serve-mode subscription routing (SPE-41344, Fix 2).

Portal subscriptions and logsSubscribe are websocket-only methods. These
tests drive the real WebsocketSession and RoutedReadTransport over scripted
fake sockets: the subscription frames must be written to the sockets (never
POSTed to the RPC endpoint over HTTP), the acknowledgement must be read back
from the same socket, and a data frame that arrives while a subscription is
being acknowledged must be buffered for the pump, not consumed as the ack.
The serve test then runs one bounded ``serve_once`` cycle over the scripted
sockets and checks the portal event was pumped into the live paper root.
Offline: no real socket is opened.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.datafeed import feed_loop
from pumpgrok.datafeed.transport import RoutedReadTransport, WebsocketSession
from pumpgrok.replay.clock import WallClock
from pumpgrok.risk.limits import EngineLimits

_PORTAL_URL = "wss://portal.example.invalid/api/data"
_RPC_URL = "https://rpc.example.invalid"
_MINT = "4Nd1mPzVrz5nJWKY7VFJzHFDvxJrQZqZqZqZqZqZqZqZ"
_CREATE_FRAME = {
    "txType": "create",
    "mint": _MINT,
    "signature": "5VERv8pNwcbxQZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZ",
    "name": "Scripted Token",
    "symbol": "SCR",
}
_CLOSE: object = object()


class _FakeSocket:
    """A scripted websocket: send() records the frame and queues the reply.

    ``replies`` maps each sent frame to the inbound messages the fake server
    sends back, in order. Portal acks and JSON-RPC results are built by the
    helpers below; any extra scripted data frames ride along in the list.
    """

    def __init__(self, replies: Any) -> None:
        self.sent: list[dict[str, object]] = []
        self._replies = replies
        self._incoming: asyncio.Queue[object] = asyncio.Queue()

    async def send(self, data: str) -> None:
        frame = json.loads(data)
        assert isinstance(frame, dict)
        self.sent.append(frame)
        for message in self._replies(frame):
            await self._incoming.put(json.dumps(message))

    def __aiter__(self) -> AsyncIterator[object]:
        return self

    async def __anext__(self) -> object:
        item = await self._incoming.get()
        if item is _CLOSE:
            raise StopAsyncIteration
        return item

    async def close(self) -> None:
        await self._incoming.put(_CLOSE)


class _FakeConnect:
    def __init__(self, socket: _FakeSocket) -> None:
        self._socket = socket

    async def __aenter__(self) -> _FakeSocket:
        return self._socket

    async def __aexit__(self, *exc: object) -> bool:
        return False


def _connect_for(socket: _FakeSocket) -> Any:
    def connect_fn(url: str, **kwargs: object) -> _FakeConnect:
        del url, kwargs
        return _FakeConnect(socket)

    return connect_fn


def _portal_replies(frame: dict[str, object]) -> list[dict[str, object]]:
    return [{"message": f"Successfully subscribed: {frame.get('method')}"}]


def _logs_replies(frame: dict[str, object]) -> list[dict[str, object]]:
    return [{"jsonrpc": "2.0", "id": frame.get("id"), "result": 987654}]


class _FakeHttp:
    def __init__(self) -> None:
        self.sent: list[dict[str, object]] = []

    async def send(self, url: str, frame: dict[str, object]) -> object:
        del url
        self.sent.append(frame)
        return {"jsonrpc": "2.0", "id": frame.get("id"), "result": {}}


async def test_session_buffers_data_frame_that_beats_the_ack() -> None:
    """A data frame arriving before the ack is buffered for frames(), not eaten."""

    def replies(frame: dict[str, object]) -> list[dict[str, object]]:
        return [_CREATE_FRAME, *_portal_replies(frame)]

    socket = _FakeSocket(replies)
    session = WebsocketSession(_PORTAL_URL, connect_fn=_connect_for(socket))
    try:
        ack = await session.send(
            {"method": "subscribeNewToken"},
            is_response=lambda p: "message" in p and "txType" not in p,
        )
        assert ack["message"] == "Successfully subscribed: subscribeNewToken"
        frames = session.frames()
        assert await anext(frames) == _CREATE_FRAME
        await frames.aclose()
    finally:
        await session.aclose()
    assert [frame["method"] for frame in socket.sent] == ["subscribeNewToken"]


async def test_routed_transport_sends_subscriptions_on_sockets_not_http() -> None:
    portal_socket = _FakeSocket(_portal_replies)
    logs_socket = _FakeSocket(_logs_replies)
    http = _FakeHttp()
    routed = RoutedReadTransport(
        http=http,
        portal=WebsocketSession(_PORTAL_URL, connect_fn=_connect_for(portal_socket)),
        logs=WebsocketSession("wss://rpc.example.invalid", connect_fn=_connect_for(logs_socket)),
    )
    try:
        ack = await routed.send(_RPC_URL, {"method": "subscribeMigration"})
        assert isinstance(ack, dict) and "message" in ack
        result = await routed.send(
            _RPC_URL,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "logsSubscribe",
                "params": [{"mentions": ["prog"]}, {"commitment": "confirmed"}],
            },
        )
        assert isinstance(result, dict) and result["result"] == 987654
        await routed.send(
            _RPC_URL,
            {"jsonrpc": "2.0", "id": 4, "method": "getAccountInfo", "params": ["x"]},
        )
    finally:
        await routed.aclose()
    assert [frame["method"] for frame in portal_socket.sent] == ["subscribeMigration"]
    assert [frame["method"] for frame in logs_socket.sent] == ["logsSubscribe"]
    assert [frame["method"] for frame in http.sent] == ["getAccountInfo"]


def test_serve_once_pumps_scripted_portal_event_into_the_root(tmp_path: Path) -> None:
    """One bounded serve cycle: subscriptions on the sockets, the create frame pumped."""

    def portal_replies(frame: dict[str, object]) -> list[dict[str, object]]:
        replies = _portal_replies(frame)
        if frame.get("method") == "subscribeNewToken":
            replies.append(_CREATE_FRAME)
        return replies

    portal_socket = _FakeSocket(portal_replies)
    logs_socket = _FakeSocket(_logs_replies)
    sockets = {_PORTAL_URL: portal_socket, "wss://rpc.example.invalid": logs_socket}

    def factory(url: str) -> WebsocketSession:
        return WebsocketSession(url, connect_fn=_connect_for(sockets[url]))

    http = _FakeHttp()
    result = feed_loop.serve_once(
        endpoint=_RPC_URL,
        transport=http,
        clock=WallClock(),
        data_dir=tmp_path,
        killswitch_path=tmp_path / "desk" / "KILLSWITCH",
        budget=RiskBudget(),
        limits=EngineLimits(),
        once=True,
        rng_seed=7,
        portal_ws_url=_PORTAL_URL,
        pump_window_s=0.5,
        session_factory=factory,
    )
    assert result == 0
    assert [frame["method"] for frame in portal_socket.sent] == [
        "subscribeNewToken",
        "subscribeMigration",
    ]
    assert [frame["method"] for frame in logs_socket.sent] == ["logsSubscribe"]
    assert http.sent == []
    feed_log = (tmp_path / "live-ticks" / "feed.jsonl").read_text(encoding="utf-8")
    assert _MINT in feed_log


class _FailingConnect:
    """A connect whose __aenter__ raises, as websockets does on HTTP 502."""

    async def __aenter__(self) -> _FakeSocket:
        raise ConnectionError("scripted connect failure")

    async def __aexit__(self, *exc: object) -> bool:
        raise AttributeError("'connect' object has no attribute 'connection'")


class _FastClock(WallClock):
    """A wall clock whose sleeps are recorded and return after one yield."""

    def __init__(self) -> None:
        self.sleeps: list[float] = []

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        await asyncio.sleep(0)


def test_serve_once_retries_a_refused_portal_connect(tmp_path: Path) -> None:
    """The portal refuses the first connect (provider down at startup, the
    2026-12-04 outage): the serve retries in-process instead of dying, and
    the bounded cycle still completes and pumps the create frame."""

    def portal_replies(frame: dict[str, object]) -> list[dict[str, object]]:
        replies = _portal_replies(frame)
        if frame.get("method") == "subscribeNewToken":
            replies.append(_CREATE_FRAME)
        return replies

    portal_socket = _FakeSocket(portal_replies)
    logs_socket = _FakeSocket(_logs_replies)
    portal_attempts = 0

    def portal_connect(url: str, **kwargs: object) -> Any:
        del url, kwargs
        nonlocal portal_attempts
        portal_attempts += 1
        if portal_attempts == 1:
            return _FailingConnect()
        return _FakeConnect(portal_socket)

    def factory(url: str) -> WebsocketSession:
        if url == _PORTAL_URL:
            return WebsocketSession(url, connect_fn=portal_connect)
        return WebsocketSession(url, connect_fn=_connect_for(logs_socket))

    http = _FakeHttp()
    result = feed_loop.serve_once(
        endpoint=_RPC_URL,
        transport=http,
        clock=_FastClock(),
        data_dir=tmp_path,
        killswitch_path=tmp_path / "desk" / "KILLSWITCH",
        budget=RiskBudget(),
        limits=EngineLimits(),
        once=True,
        rng_seed=7,
        portal_ws_url=_PORTAL_URL,
        pump_window_s=0.5,
        session_factory=factory,
    )
    assert result == 0
    assert portal_attempts == 2
    assert [frame["method"] for frame in portal_socket.sent] == [
        "subscribeNewToken",
        "subscribeMigration",
    ]
    assert [frame["method"] for frame in logs_socket.sent] == ["logsSubscribe"]
    feed_log = (tmp_path / "live-ticks" / "feed.jsonl").read_text(encoding="utf-8")
    assert _MINT in feed_log


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__]))
