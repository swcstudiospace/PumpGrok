"""`run --record` must subscribe on its sockets before pumping them.

PumpPortal and the Solana RPC websocket send nothing until a subscription
frame is written to the socket. The record session used to open both sockets
as bare read streams and never subscribe, so a live recording stayed silent
for its whole duration and failed to seal ("cannot seal a dataset without
observations"). These tests drive ``record_session`` over scripted fake
sockets: the subscriptions must be written to the sockets (never POSTed over
HTTP), and the data frames the subscriptions produce must reach feed.jsonl.
Offline: no real socket is opened.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import pytest

from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.datafeed import feed_loop
from pumpgrok.datafeed.transport import WebsocketSession
from pumpgrok.replay.clock import WallClock
from pumpgrok.risk.limits import EngineLimits

_PORTAL_URL = "wss://portal.example.invalid/api/data"
_RPC_URL = "https://rpc.example.invalid"
_LOGS_URL = "wss://rpc.example.invalid"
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
    """A scripted websocket that answers only after a subscription is sent."""

    def __init__(self, replies: Callable[[dict[str, object]], list[dict[str, object]]]) -> None:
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
    replies: list[dict[str, object]] = [
        {"message": f"Successfully subscribed: {frame.get('method')}"}
    ]
    if frame.get("method") == "subscribeNewToken":
        replies.append(_CREATE_FRAME)
    return replies


def _logs_replies(frame: dict[str, object]) -> list[dict[str, object]]:
    return [{"jsonrpc": "2.0", "id": frame.get("id"), "result": 987654}]


class _FakeHttp:
    def __init__(self) -> None:
        self.sent: list[dict[str, object]] = []

    async def send(self, url: str, frame: dict[str, object]) -> object:
        del url
        self.sent.append(frame)
        return {"jsonrpc": "2.0", "id": frame.get("id"), "result": None}


def _record(tmp_path: Path, portal: _FakeSocket, logs: _FakeSocket, http: _FakeHttp) -> Path:
    sockets = {_PORTAL_URL: portal, _LOGS_URL: logs}

    def factory(url: str) -> WebsocketSession:
        return WebsocketSession(url, connect_fn=_connect_for(sockets[url]))

    dataset = tmp_path / "datasets" / "scripted"
    # The scripted create frame carries no curve account, so no tick is observed
    # and the seal refuses; the subscriptions and the recorded frames are what
    # this test checks.
    with pytest.raises(ValueError, match="without observations"):
        feed_loop.record_session(
            dataset,
            duration_s=0.5,
            mints=None,
            clock=WallClock(),
            transport=http,
            recorder_factory=feed_loop.recorder_factory,
            endpoint=_RPC_URL,
            budget=RiskBudget(),
            limits=EngineLimits(),
            rng_seed=7,
            portal_ws_url=_PORTAL_URL,
            session_factory=factory,
        )
    return dataset


def test_record_session_subscribes_on_both_sockets(tmp_path: Path) -> None:
    portal, logs, http = _FakeSocket(_portal_replies), _FakeSocket(_logs_replies), _FakeHttp()
    _record(tmp_path, portal, logs, http)
    assert [frame["method"] for frame in portal.sent] == [
        "subscribeNewToken",
        "subscribeMigration",
    ]
    assert [frame["method"] for frame in logs.sent] == ["logsSubscribe"]
    assert all(frame.get("method") != "logsSubscribe" for frame in http.sent)


def test_record_session_writes_subscribed_frames_to_the_feed(tmp_path: Path) -> None:
    portal, logs, http = _FakeSocket(_portal_replies), _FakeSocket(_logs_replies), _FakeHttp()
    dataset = _record(tmp_path, portal, logs, http)
    feed = (dataset / "feed.jsonl").read_text(encoding="utf-8")
    assert _MINT in feed
    # Subscription acknowledgements are not feed frames.
    assert "Successfully subscribed" not in feed


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__]))
