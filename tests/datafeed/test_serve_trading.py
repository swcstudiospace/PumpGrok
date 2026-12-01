"""Serve-mode paper trading (SPE-41347, OD-04 wiring).

The wired serve composes the trading desk over the live paper root: portal
creates admit a mint, logs trade events become curve ticks on the bridge's
bus, the trader handler steps the strategy runtime, and its intents route
through the intent router into the root's paper adapter. These tests drive
one bounded ``serve_once`` cycle over scripted fake sockets (no network):

- with the operator ledger at ``autonomous-paper``, a scripted breakout
  fills on paper and the serve ledger records the order under source
  ``paper``;
- with no operator ledger at all, the level defaults to ``manual-ticket``,
  the same breakout is refused, the refusal is journaled, and nothing fills;
- at ``autonomous-paper`` under the production engine limits, the fill is
  refused ``size_too_small``: the canonical strategy's fixed 1_000_000
  lamport intent is below the desk's 10_000_000 lamport minimum trade.
  The fill test therefore runs with a test-local minimum that admits the
  canonical intent; reconciling strategy size with the desk minimum is an
  operator sizing decision, not something the wiring decides.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import struct
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.datafeed import feed_loop
from pumpgrok.datafeed.logs import PUMP_PROGRAM_ID
from pumpgrok.datafeed.transport import WebsocketSession
from pumpgrok.ledger.autonomy import autonomy_rows
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import WallClock, format_ts_utc
from pumpgrok.risk.limits import EngineLimits

_PORTAL_URL = "wss://portal.example.invalid/api/data"
_RPC_URL = "https://rpc.example.invalid"
_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def _b58(raw: bytes) -> str:
    number = int.from_bytes(raw, "big")
    out = ""
    while number:
        number, rem = divmod(number, 58)
        out = _ALPHABET[rem] + out
    pad = len(raw) - len(raw.lstrip(b"\0"))
    return "1" * pad + out


def _pubkey(index: int) -> tuple[bytes, str]:
    raw = bytes([index]) * 32
    return raw, _b58(raw)


MINT_RAW, _MINT = _pubkey(1)
_USER_RAW, _USER = _pubkey(3)
_TRADE_DISC = hashlib.sha256(b"event:TradeEvent").digest()[:8]
_CREATE_FRAME = {
    "txType": "create",
    "mint": _MINT,
    "signature": "5VERv8pNwcbxQZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZ",
    "name": "Scripted Token",
    "symbol": "SCR",
}
_CLOSE: object = object()


def _u64(value: int) -> bytes:
    return struct.pack("<Q", value)


def _i64(value: int) -> bytes:
    return struct.pack("<q", value)


def _encode_trade(*, vsol: int, vtok: int) -> bytes:
    """Borsh-encode a TradeEvent in the field order pump_events decodes."""
    text = b"swap"
    return b"".join(
        [
            _TRADE_DISC,
            MINT_RAW,
            _u64(1_000),
            _u64(2_000),
            b"\x01",
            _USER_RAW,
            _i64(1_767_225_600),
            _u64(vsol),
            _u64(vtok),
            _u64(7),
            _u64(8),
            bytes(32),
            _u64(0),
            _u64(0),
            bytes(32),
            _u64(0),
            _u64(0),
            b"\x00",
            _u64(0),
            _u64(0),
            _u64(0),
            _i64(0),
            struct.pack("<I", len(text)) + text,
            b"\x00",
        ]
    )


def _logs_frame(signature: str, vsol: int) -> dict[str, object]:
    event = _encode_trade(vsol=vsol, vtok=1_000_000)
    logs = [
        f"Program {PUMP_PROGRAM_ID} invoke [1]",
        "Program data: " + base64.b64encode(event).decode("ascii"),
        f"Program {PUMP_PROGRAM_ID} success",
    ]
    return {
        "jsonrpc": "2.0",
        "method": "logsNotification",
        "params": {
            "result": {
                "context": {"slot": 1},
                "value": {"signature": signature, "err": None, "logs": logs},
            },
            "subscription": 987654,
        },
    }


class _FakeSocket:
    """A scripted websocket: send() records the frame and queues the replies."""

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
    replies: list[dict[str, object]] = [
        {"message": f"Successfully subscribed: {frame.get('method')}"}
    ]
    if frame.get("method") == "subscribeNewToken":
        replies.append(_CREATE_FRAME)
    return replies


def _logs_replies(frame: dict[str, object]) -> list[dict[str, object]]:
    # Trades for the created mint: price 1000, then 1020 lamports per token
    # unit -- a 2% rise, over the serve desk's 1% breakout threshold. The
    # pair is sent twice (distinct signatures): the strategy is one-shot,
    # so the repeat can only help if an early frame is dropped.
    pair = [
        _logs_frame("SIG-TRADE-1", vsol=1_000_000_000),
        _logs_frame("SIG-TRADE-2", vsol=1_020_000_000),
        _logs_frame("SIG-TRADE-3", vsol=1_000_000_000),
        _logs_frame("SIG-TRADE-4", vsol=1_020_000_000),
    ]
    return [{"jsonrpc": "2.0", "id": frame.get("id"), "result": 987654}, *pair]


class _DelayedDataSocket(_FakeSocket):
    """A fake socket whose data frames land at a realistic pace after the ack.

    Two live-desk timings are reproduced. The portal create must be pumped
    (admitting the mint to the watch set) before the logs trades are pumped,
    or the trades drop as unwatched. And the bus's curve-tick lane coalesces
    bursts to the latest tick per mint, so ticks scripted back-to-back would
    merge into one; spaced a fraction apart, each is delivered in turn --
    the pacing the live desk gets from the real network.
    """

    _PACE_S = 0.6

    def __init__(self, replies: Any) -> None:
        super().__init__(replies)
        self._scheduled: set[asyncio.Task[None]] = set()

    async def send(self, data: str) -> None:
        frame = json.loads(data)
        assert isinstance(frame, dict)
        self.sent.append(frame)
        messages = self._replies(frame)
        if messages:
            await self._incoming.put(json.dumps(messages[0]))
        for index, message in enumerate(messages[1:], start=1):
            task = asyncio.create_task(self._put_later(message, self._PACE_S * index))
            self._scheduled.add(task)
            task.add_done_callback(self._scheduled.discard)

    async def _put_later(self, message: dict[str, object], delay_s: float) -> None:
        await asyncio.sleep(delay_s)
        await self._incoming.put(json.dumps(message))


class _FakeHttp:
    def __init__(self) -> None:
        self.sent: list[dict[str, object]] = []

    async def send(self, url: str, frame: dict[str, object]) -> object:
        del url
        self.sent.append(frame)
        return {"jsonrpc": "2.0", "id": frame.get("id"), "result": {}}


def _serve(tmp_path: Path, operator_ledger_path: Path, limits: EngineLimits | None = None) -> int:
    portal_socket = _FakeSocket(_portal_replies)
    logs_socket = _DelayedDataSocket(_logs_replies)
    sockets = {_PORTAL_URL: portal_socket, "wss://rpc.example.invalid": logs_socket}

    def factory(url: str) -> WebsocketSession:
        return WebsocketSession(url, connect_fn=_connect_for(sockets[url]))

    return feed_loop.serve_once(
        endpoint=_RPC_URL,
        transport=_FakeHttp(),
        clock=WallClock(),
        data_dir=tmp_path / "serve",
        budget=RiskBudget(),
        limits=limits if limits is not None else EngineLimits(),
        once=True,
        rng_seed=7,
        portal_ws_url=_PORTAL_URL,
        pump_window_s=4.0,
        session_factory=factory,
        operator_ledger_path=operator_ledger_path,
    )


def _operator_ledger(path: Path, policy: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    store = LedgerStore(path)
    try:
        for row in autonomy_rows(
            policy,
            "human:Ove",
            previous="manual-ticket",
            ts_utc=format_ts_utc(1_767_225_600.0),
            source="paper",
            correlation_id="serve-trading-test",
        ):
            store.append(**row)
    finally:
        store.close()
    return path


def test_serve_trades_on_paper_at_autonomous_paper(tmp_path: Path) -> None:
    """Scripted breakout -> strategy intent -> paper fill in the serve ledger."""
    operator_ledger = _operator_ledger(tmp_path / "operator" / "ledger.sqlite", "autonomous-paper")
    # Test-local minimum trade: the canonical intent is 1_000_000 lamports,
    # below the production 10_000_000 minimum (see the module docstring).
    limits = EngineLimits(min_trade_lamports=1_000_000)
    assert _serve(tmp_path, operator_ledger, limits) == 0

    store = LedgerStore(tmp_path / "serve" / "ledger.sqlite")
    try:
        placed = store.read(types=["OrderPlaced"], limit=None)
        refusals = [
            event
            for event in store.read(types=["JournalNote"], limit=None)
            if "intent refused" in str(event.get("payload", {}).get("text", ""))
        ]
    finally:
        store.close()
    assert placed, "expected at least one paper OrderPlaced row"
    assert all(event.get("source") == "paper" for event in placed)
    assert refusals == []


def test_serve_refuses_and_journals_below_autonomous_paper(tmp_path: Path) -> None:
    """No operator ledger: manual-ticket default, journaled refusal, no fill."""
    absent = tmp_path / "operator" / "ledger.sqlite"
    assert _serve(tmp_path, absent) == 0
    assert not absent.exists(), "reading the level must not create the operator ledger"

    store = LedgerStore(tmp_path / "serve" / "ledger.sqlite")
    try:
        placed = store.read(types=["OrderPlaced"], limit=None)
        refusals = [
            event
            for event in store.read(types=["JournalNote"], limit=None)
            if "below autonomous-paper" in str(event.get("payload", {}).get("text", ""))
        ]
    finally:
        store.close()
    assert placed == []
    assert refusals, "expected the below-autonomy refusal to be journaled"


def test_serve_refuses_canonical_intent_under_production_limits(tmp_path: Path) -> None:
    """Production minimum trade (10_000_000) refuses the 1_000_000 intent.

    Pins the sizing gap on the record: at full autonomy the pipeline
    decides, the risk engine refuses ``size_too_small`` at ACCEPTED, the
    adapter records OrderRejected, the serve journals the refusal, and
    nothing fills.
    """
    operator_ledger = _operator_ledger(tmp_path / "operator" / "ledger.sqlite", "autonomous-paper")
    assert _serve(tmp_path, operator_ledger) == 0

    store = LedgerStore(tmp_path / "serve" / "ledger.sqlite")
    try:
        placed = store.read(types=["OrderPlaced"], limit=None)
        rejected = store.read(types=["OrderRejected"], limit=None)
        notes = [
            event
            for event in store.read(types=["JournalNote"], limit=None)
            if "size_too_small" in str(event.get("payload", {}).get("text", ""))
        ]
    finally:
        store.close()
    assert placed == []
    assert rejected, "expected the adapter to record the risk refusal"
    assert notes, "expected the serve to journal the size_too_small refusal"


def test_operator_autonomy_defaults_without_creating_the_ledger(tmp_path: Path) -> None:
    absent = tmp_path / "nope" / "ledger.sqlite"
    assert feed_loop._operator_autonomy(absent) == "manual-ticket"
    assert not absent.exists()

    ledger = _operator_ledger(tmp_path / "op" / "ledger.sqlite", "autonomous-paper")
    assert feed_loop._operator_autonomy(ledger) == "autonomous-paper"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__]))
