"""WebsocketSession in-process recovery (SPE-41347 follow-up).

On 2026-12-01 a PumpPortal ConnectionClosedError propagated out of the
serve and the process exited (systemd restarted it; 11 s gap). These tests
drive the real WebsocketSession over scripted fake sockets: when a socket
dies mid-stream the session must reconnect in-process, replay its active
subscriptions on the new socket, and keep delivering frames to frames()
consumers with no exception escaping; repeated failures must back off on
the injected clock instead of hot-looping. Offline: no real socket.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

import pytest

from pumpgrok.datafeed.transport import WebsocketSession
from pumpgrok.replay.clock import WallClock

_PORTAL_URL = "wss://portal.example.invalid/api/data"
_DIE: object = object()
_CLOSE: object = object()


class _RecordingClock(WallClock):
    """A wall clock whose sleeps are recorded and return after one loop yield."""

    def __init__(self) -> None:
        self.sleeps: list[float] = []

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        await asyncio.sleep(0)


class _FakeSocket:
    """A scripted websocket that can die mid-stream.

    ``replies`` maps each sent frame to the inbound messages queued back.
    A ``_DIE`` marker in the incoming queue raises ConnectionError from
    __anext__ (a dropped connection); ``_CLOSE`` ends the stream cleanly.
    """

    def __init__(self, replies: Any, *, script: list[object] | None = None) -> None:
        self.sent: list[dict[str, object]] = []
        self._replies = replies
        self._incoming: asyncio.Queue[object] = asyncio.Queue()
        for item in script or []:
            self._incoming.put_nowait(item)

    async def send(self, data: str) -> None:
        frame = json.loads(data)
        assert isinstance(frame, dict)
        self.sent.append(frame)
        for message in self._replies(frame):
            await self._incoming.put(message if message is _DIE else json.dumps(message))

    def __aiter__(self) -> AsyncIterator[object]:
        return self

    async def __anext__(self) -> object:
        item = await self._incoming.get()
        if item is _DIE:
            raise ConnectionError("scripted drop")
        if item is _CLOSE:
            raise StopAsyncIteration
        return item


class _FakeConnect:
    def __init__(self, socket: _FakeSocket) -> None:
        self._socket = socket

    async def __aenter__(self) -> _FakeSocket:
        return self._socket

    async def __aexit__(self, *exc: object) -> bool:
        return False


def _connect_sequence(sockets: list[_FakeSocket]) -> Any:
    remaining = list(sockets)

    def connect_fn(url: str, **kwargs: object) -> _FakeConnect:
        del url, kwargs
        return _FakeConnect(remaining.pop(0))

    return connect_fn


def _portal_replies(frame: dict[str, object]) -> list[dict[str, object]]:
    return [{"message": f"Successfully subscribed: {frame.get('method')}"}]


def _is_ack(payload: dict[str, object]) -> bool:
    return "message" in payload and "txType" not in payload


async def test_session_reconnects_resubscribes_and_keeps_delivering() -> None:
    """The portal socket dies mid-stream; frames keep reaching the consumer."""
    create_1 = {"txType": "create", "mint": "MINT1", "signature": "sig1"}
    create_2 = {"txType": "create", "mint": "MINT2", "signature": "sig2"}

    def replies_1(frame: dict[str, object]) -> list[object]:
        return [*_portal_replies(frame), create_1, _DIE]

    def replies_2(frame: dict[str, object]) -> list[dict[str, object]]:
        return [*_portal_replies(frame), create_2]

    socket_1 = _FakeSocket(replies_1)
    socket_2 = _FakeSocket(replies_2)
    clock = _RecordingClock()
    session = WebsocketSession(
        _PORTAL_URL, clock=clock, connect_fn=_connect_sequence([socket_1, socket_2])
    )
    try:
        ack = await session.send({"method": "subscribeNewToken"}, is_response=_is_ack)
        assert ack["message"] == "Successfully subscribed: subscribeNewToken"
        frames = session.frames()
        assert await anext(frames) == create_1
        # The socket has now died; the next frame arrives over the new
        # socket after an in-process reconnect + resubscribe, and no
        # exception escapes to the consumer.
        assert await anext(frames) == create_2
        await frames.aclose()
    finally:
        await session.aclose()
    assert [frame["method"] for frame in socket_2.sent] == ["subscribeNewToken"]
    assert session.reconnects == 1
    # The first recorded sleep is the reconnect backoff (the session's
    # socket-wait poll may add small entries afterwards).
    assert clock.sleeps[0] == 1.0


async def test_repeated_failures_back_off_instead_of_hot_looping() -> None:
    """Every socket dies on sight: delays grow 1, 2, 4, ... and cap at 16."""
    clock = _RecordingClock()

    def connect_fn(url: str, **kwargs: object) -> _FakeConnect:
        del url, kwargs
        return _FakeConnect(_FakeSocket(_portal_replies, script=[_DIE]))

    session = WebsocketSession(_PORTAL_URL, clock=clock, connect_fn=connect_fn)
    frames = session.frames()
    task = asyncio.create_task(anext(frames))
    try:
        await asyncio.sleep(0.2)
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await frames.aclose()
        await session.aclose()
    backoffs = [delay for delay in clock.sleeps if delay >= 1.0]
    assert backoffs[:6] == [1.0, 2.0, 4.0, 8.0, 16.0, 16.0]
    assert session.reconnects >= 6


class _FailingConnect:
    """A connect whose __aenter__ raises, as websockets does on HTTP 502.

    Its __aexit__ mirrors websockets 17.3: it assumes the connection the
    failed __aenter__ never created, so calling it raises AttributeError.
    """

    async def __aenter__(self) -> _FakeSocket:
        raise ConnectionError("scripted connect failure")

    async def __aexit__(self, *exc: object) -> bool:
        raise AttributeError("'connect' object has no attribute 'connection'")


async def test_failed_connect_neither_poisons_the_session_nor_breaks_aclose() -> None:
    """A refused startup connect (the 2026-12-04 PumpPortal 502): send()
    raises the real error, the next send() re-attempts the connect and
    succeeds, and aclose() never trips over the half-entered context."""
    socket = _FakeSocket(_portal_replies)
    attempts = 0

    def connect_fn(url: str, **kwargs: object) -> Any:
        del url, kwargs
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return _FailingConnect()
        return _FakeConnect(socket)

    session = WebsocketSession(_PORTAL_URL, connect_fn=connect_fn)
    try:
        with pytest.raises(ConnectionError):
            await session.send({"method": "subscribeNewToken"}, is_response=_is_ack)
        ack = await session.send({"method": "subscribeNewToken"}, is_response=_is_ack)
        assert ack["message"] == "Successfully subscribed: subscribeNewToken"
    finally:
        await session.aclose()
    assert attempts == 2


async def test_send_during_a_reconnect_waits_and_succeeds() -> None:
    """A subscribe issued while the socket is down is sent on the new socket."""

    def replies_1(frame: dict[str, object]) -> list[object]:
        return [*_portal_replies(frame), _DIE]

    socket_1 = _FakeSocket(replies_1)
    socket_2 = _FakeSocket(_portal_replies)
    backing_off, resume = asyncio.Event(), asyncio.Event()

    class _HeldClock(WallClock):
        async def sleep(self, seconds: float) -> None:
            if seconds >= 1.0:
                backing_off.set()
                await resume.wait()
            else:
                await asyncio.sleep(0)

    session = WebsocketSession(
        _PORTAL_URL, clock=_HeldClock(), connect_fn=_connect_sequence([socket_1, socket_2])
    )
    try:
        await session.send({"method": "subscribeNewToken"}, is_response=_is_ack)
        await asyncio.wait_for(backing_off.wait(), 2.0)
        pending = asyncio.create_task(
            session.send({"method": "subscribeMigration"}, is_response=_is_ack)
        )
        await asyncio.sleep(0)
        resume.set()
        ack = await asyncio.wait_for(pending, 2.0)
    finally:
        await session.aclose()
    assert ack["message"] == "Successfully subscribed: subscribeMigration"
    assert [frame["method"] for frame in socket_2.sent] == [
        "subscribeNewToken",
        "subscribeMigration",
    ]


async def test_send_on_a_closed_session_is_refused() -> None:
    session = WebsocketSession(
        _PORTAL_URL, connect_fn=_connect_sequence([_FakeSocket(_portal_replies)])
    )
    await session.send({"method": "subscribeNewToken"}, is_response=_is_ack)
    await session.aclose()
    with pytest.raises(ConnectionError, match="closed"):
        await session.send({"method": "subscribeMigration"}, is_response=_is_ack)


async def test_aclose_after_a_failed_connect_does_not_raise() -> None:
    """aclose() on a session whose only connect failed must be clean."""

    def connect_fn(url: str, **kwargs: object) -> _FailingConnect:
        del url, kwargs
        return _FailingConnect()

    session = WebsocketSession(_PORTAL_URL, connect_fn=connect_fn)
    with pytest.raises(ConnectionError):
        await session.send({"method": "subscribeNewToken"}, is_response=_is_ack)
    await session.aclose()


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__]))
