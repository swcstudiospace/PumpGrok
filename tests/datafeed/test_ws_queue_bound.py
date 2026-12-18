"""WebsocketSession data queue bound (memory forensic, 2026-12-18).

The Solana RPC logs session's ``_data`` queue was unbounded: the reader
task drains the logsSubscribe firehose (~17,200 frames/min measured)
into it while the serve's pump consumer processes ~0.4-1.6k frames/min,
so decoded payloads accumulated at ~50-85 MB/min RSS until the serve
was SIGKILLed at ~3.1-3.6 GB on a ~40 min cadence. The queue is now
bounded with drop-oldest eviction, counted in ``data_evictions`` --
the LivePriceSource.observe pattern: a capacity bound is a bound on
memory, never a reason to kill the feed.

These tests drive the real session's dispatch path. Offline: no socket.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

import pytest

from pumpgrok.datafeed.transport import WebsocketSession

_PORTAL_URL = "wss://portal.example.invalid/api/data"
_LOGS_URL = "wss://api.mainnet-beta.solana.com"


def _frame(seq: int) -> str:
    return json.dumps({"seq": seq, "mint": "MINT", "signature": f"sig{seq}"})


async def test_firehose_with_stalled_consumer_stays_bounded_and_counts_evictions() -> None:
    """5,000 frames dispatched with no consumer: depth never exceeds the
    bound, the retained frames are the newest ones, and every dropped
    frame is counted."""
    session = WebsocketSession(_LOGS_URL)
    produced = 5_000
    try:
        for seq in range(produced):
            await session._dispatch(_frame(seq))
            assert session._data.qsize() <= session._data.maxsize
        bound = session._data.maxsize
        assert 0 < bound < produced
        assert session.data_evictions == produced - bound
        retained = [session._data.get_nowait()["seq"] for _ in range(bound)]
        # Drop-oldest: what remains is the tail of the stream, in order.
        assert retained == list(range(produced - bound, produced))
    finally:
        await session.aclose()


async def test_configured_bound_is_respected() -> None:
    session = WebsocketSession(_LOGS_URL, data_maxsize=8)
    try:
        for seq in range(20):
            await session._dispatch(_frame(seq))
        assert session._data.qsize() == 8
        assert session.data_evictions == 12
    finally:
        await session.aclose()


async def test_invalid_bound_is_rejected() -> None:
    with pytest.raises(ValueError):
        WebsocketSession(_LOGS_URL, data_maxsize=0)


class _FakeSocket:
    """Scripted socket: on subscribe, replies with the ack then data frames."""

    def __init__(self, data_frames: list[dict[str, object]]) -> None:
        self._incoming: asyncio.Queue[object] = asyncio.Queue()
        self._data_frames = data_frames

    async def send(self, data: str) -> None:
        frame = json.loads(data)
        assert isinstance(frame, dict)
        await self._incoming.put(json.dumps({"message": "Successfully subscribed"}))
        for item in self._data_frames:
            await self._incoming.put(json.dumps(item))

    def __aiter__(self) -> AsyncIterator[object]:
        return self

    async def __anext__(self) -> object:
        return await self._incoming.get()


class _FakeConnect:
    def __init__(self, socket: _FakeSocket) -> None:
        self._socket = socket

    async def __aenter__(self) -> _FakeSocket:
        return self._socket

    async def __aexit__(self, *exc: object) -> bool:
        return False


async def test_consumer_that_keeps_up_receives_every_frame_in_order() -> None:
    """No behavioural change under a keeping-up consumer: every frame,
    in arrival order, zero evictions (PR #184 semantics preserved)."""
    data = [{"txType": "create", "mint": "MINT", "seq": seq} for seq in range(50)]
    socket = _FakeSocket(data)

    def connect_fn(url: str, **kwargs: object) -> _FakeConnect:
        del url, kwargs
        return _FakeConnect(socket)

    def is_ack(payload: dict[str, object]) -> bool:
        return "message" in payload and "txType" not in payload

    session = WebsocketSession(_PORTAL_URL, connect_fn=connect_fn)
    try:
        ack = await session.send({"method": "subscribeNewToken"}, is_response=is_ack)
        assert ack["message"] == "Successfully subscribed"
        frames = session.frames()
        received: list[Any] = [await anext(frames) for _ in data]
        assert received == data
        assert session.data_evictions == 0
        await frames.aclose()
    finally:
        await session.aclose()


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__]))
