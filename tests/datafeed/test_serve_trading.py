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
- the serve sizes its intents from the operator budget (per-trade
  fraction x paper equity): at production settings the fill's size is
  exactly that product and passes the production minimum trade, while a
  budget whose product falls below the minimum is refused
  ``size_too_small`` by the risk engine, never rounded up;
- the exit cycle closes what the serve opens: a mark that moves past
  take-profit ends in an exit fill and a closed position, and so does a
  position held past its max-hold deadline;
- a position whose mint goes quiet after the fill is blind-flattened
  at last good by the exit cycle's blind pass, not stranded open;
- with the paper-mark gate widened (human:Ove, 2026-12-13), a held
  position is marked from the same rpc ticks, so further breakouts fill
  beside it up to the max-open-positions limit, which still refuses
  the next one.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import struct
import threading
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from pumpgrok.config.sections.engine import ExitsSettings
from pumpgrok.core.approvals import ApprovalRecord
from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.datafeed import feed_loop
from pumpgrok.datafeed.logs import PUMP_PROGRAM_ID
from pumpgrok.datafeed.transport import WebsocketSession
from pumpgrok.ledger.autonomy import autonomy_rows
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import WallClock, format_ts_utc
from pumpgrok.risk.killswitch import KillSwitch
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
MINT2_RAW, _MINT2 = _pubkey(2)
_USER_RAW, _USER = _pubkey(3)
MINT3_RAW, _MINT3 = _pubkey(5)
MINT4_RAW, _MINT4 = _pubkey(6)
_TRADE_DISC = hashlib.sha256(b"event:TradeEvent").digest()[:8]
_CREATE_FRAME = {
    "txType": "create",
    "mint": _MINT,
    "signature": "5VERv8pNwcbxQZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZ",
    "name": "Scripted Token",
    "symbol": "SCR",
}
_CREATE_FRAME_2 = {
    "txType": "create",
    "mint": _MINT2,
    "signature": "5VERv8pNwcbxQZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZq",
    "name": "Scripted Token Two",
    "symbol": "SC2",
}
_CREATE_FRAME_3 = {
    "txType": "create",
    "mint": _MINT3,
    "signature": "5VERv8pNwcbxQZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZq",
    "name": "Scripted Token Three",
    "symbol": "SC3",
}
_CREATE_FRAME_4 = {
    "txType": "create",
    "mint": _MINT4,
    "signature": "5VERv8pNwcbxQZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZqZq",
    "name": "Scripted Token Four",
    "symbol": "SC4",
}
_CLOSE: object = object()


def _u64(value: int) -> bytes:
    return struct.pack("<Q", value)


def _i64(value: int) -> bytes:
    return struct.pack("<q", value)


def _encode_trade(*, vsol: int, vtok: int, mint_raw: bytes = MINT_RAW) -> bytes:
    """Borsh-encode a TradeEvent in the field order pump_events decodes."""
    text = b"swap"
    return b"".join(
        [
            _TRADE_DISC,
            mint_raw,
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


def _logs_frame(signature: str, vsol: int, mint_raw: bytes = MINT_RAW) -> dict[str, object]:
    event = _encode_trade(vsol=vsol, vtok=1_000_000, mint_raw=mint_raw)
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
    # Trades for the created mint on realistic pump.fun reserves (30 SOL
    # against 1_000_000 token units): spot 30_000, then 30_600 lamports
    # per unit -- a 2% rise, over the serve desk's 1% breakout threshold.
    # The pair is sent twice (distinct signatures): the strategy is
    # one-shot, so the repeat can only help if an early frame is dropped.
    pair = [
        _logs_frame("SIG-TRADE-1", vsol=30_000_000_000),
        _logs_frame("SIG-TRADE-2", vsol=30_600_000_000),
        _logs_frame("SIG-TRADE-3", vsol=30_000_000_000),
        _logs_frame("SIG-TRADE-4", vsol=30_600_000_000),
    ]
    return [{"jsonrpc": "2.0", "id": frame.get("id"), "result": 987654}, *pair]


def _portal_replies_two(frame: dict[str, object]) -> list[dict[str, object]]:
    replies: list[dict[str, object]] = [
        {"message": f"Successfully subscribed: {frame.get('method')}"}
    ]
    if frame.get("method") == "subscribeNewToken":
        replies.extend([_CREATE_FRAME, _CREATE_FRAME_2])
    return replies


def _portal_replies_four(frame: dict[str, object]) -> list[dict[str, object]]:
    replies: list[dict[str, object]] = [
        {"message": f"Successfully subscribed: {frame.get('method')}"}
    ]
    if frame.get("method") == "subscribeNewToken":
        replies.extend([_CREATE_FRAME, _CREATE_FRAME_2, _CREATE_FRAME_3, _CREATE_FRAME_4])
    return replies


def _logs_replies_four_mints(frame: dict[str, object]) -> list[dict[str, object]]:
    # A breakout pair per mint for the first three mints: flat at
    # 30_000, then the 2% rise to 30_600 that trips the serve desk's
    # breakout threshold. Flat repeats follow, so the three fills settle
    # and the exit cycle marks every held position; only then does the
    # fourth mint's breakout pair arrive, against a full book.
    frames: list[dict[str, object]] = []
    for index, raw in enumerate([MINT_RAW, MINT2_RAW, MINT3_RAW], start=1):
        frames.append(_logs_frame(f"SIG-M{index}-A", vsol=30_000_000_000, mint_raw=raw))
        frames.append(_logs_frame(f"SIG-M{index}-B", vsol=30_600_000_000, mint_raw=raw))
    for index, raw in enumerate([MINT3_RAW, MINT_RAW, MINT2_RAW], start=1):
        frames.append(_logs_frame(f"SIG-F{index}", vsol=30_600_000_000, mint_raw=raw))
    frames.append(_logs_frame("SIG-M4-A", vsol=30_000_000_000, mint_raw=MINT4_RAW))
    frames.append(_logs_frame("SIG-M4-B", vsol=30_600_000_000, mint_raw=MINT4_RAW))
    return [{"jsonrpc": "2.0", "id": frame.get("id"), "result": 987654}, *frames]


def _logs_replies_blind(frame: dict[str, object]) -> list[dict[str, object]]:
    # The bought mint's breakout pair, then silence from it: the second
    # mint's flat trades keep the pump (and so the exit cycle) running
    # past the test's blind window, but the bought mint never prices
    # again, so only the blind rule can close its position.
    frames = [
        _logs_frame("SIG-BLIND-1", vsol=30_000_000_000),
        _logs_frame("SIG-BLIND-2", vsol=30_600_000_000),
        *[
            _logs_frame(f"SIG-BLIND-B{n}", vsol=30_000_000_000, mint_raw=MINT2_RAW)
            for n in range(1, 8)
        ],
    ]
    return [{"jsonrpc": "2.0", "id": frame.get("id"), "result": 987654}, *frames]


def _logs_replies_take_profit(frame: dict[str, object]) -> list[dict[str, object]]:
    # Breakout pair as in _logs_replies (the buy fills at the 30_600
    # curve), then the curve runs to 76_500 per unit: +150% over the
    # entry, past the 120% take-profit. The last frame repeats so the
    # exit cycle sees the moved price even if a frame is dropped.
    frames = [
        _logs_frame("SIG-TP-1", vsol=30_000_000_000),
        _logs_frame("SIG-TP-2", vsol=30_600_000_000),
        _logs_frame("SIG-TP-3", vsol=30_600_000_000),
        _logs_frame("SIG-TP-4", vsol=76_500_000_000),
        _logs_frame("SIG-TP-5", vsol=76_500_000_000),
    ]
    return [{"jsonrpc": "2.0", "id": frame.get("id"), "result": 987654}, *frames]


def _logs_replies_max_hold(frame: dict[str, object]) -> list[dict[str, object]]:
    # Breakout pair, then a flat curve: no rule but max-hold can fire.
    # Six flat frames at the harness's 0.6 s pace span well over the
    # test's 1 s max-hold after the fill.
    frames = [
        _logs_frame("SIG-MH-1", vsol=30_000_000_000),
        _logs_frame("SIG-MH-2", vsol=30_600_000_000),
        *[_logs_frame(f"SIG-MH-{n}", vsol=30_600_000_000) for n in range(3, 9)],
    ]
    return [{"jsonrpc": "2.0", "id": frame.get("id"), "result": 987654}, *frames]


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


def _serve(
    tmp_path: Path,
    operator_ledger_path: Path,
    limits: EngineLimits | None = None,
    *,
    budget: RiskBudget | None = None,
    exits: ExitsSettings | None = None,
    logs_replies: Any = None,
    portal_replies: Any = None,
    pump_window_s: float = 4.0,
) -> int:
    portal_socket = _FakeSocket(portal_replies if portal_replies is not None else _portal_replies)
    logs_socket = _DelayedDataSocket(logs_replies if logs_replies is not None else _logs_replies)
    sockets = {_PORTAL_URL: portal_socket, "wss://rpc.example.invalid": logs_socket}

    def factory(url: str) -> WebsocketSession:
        return WebsocketSession(url, connect_fn=_connect_for(sockets[url]))

    return feed_loop.serve_once(
        endpoint=_RPC_URL,
        transport=_FakeHttp(),
        clock=WallClock(),
        data_dir=tmp_path / "serve",
        budget=budget if budget is not None else RiskBudget(),
        limits=limits if limits is not None else EngineLimits(),
        once=True,
        rng_seed=7,
        portal_ws_url=_PORTAL_URL,
        pump_window_s=pump_window_s,
        session_factory=factory,
        operator_ledger_path=operator_ledger_path,
        exits=exits,
        killswitch_path=tmp_path / "desk" / "KILLSWITCH",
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
    """Scripted breakout -> strategy intent -> paper fill in the serve ledger.

    Runs under the production engine limits and the production budget:
    the intent is sized from the budget (2% of the 10 SOL paper equity),
    so the fill's size is exactly 200_000_000 lamports and the
    production minimum trade passes.
    """
    operator_ledger = _operator_ledger(tmp_path / "operator" / "ledger.sqlite", "autonomous-paper")
    assert _serve(tmp_path, operator_ledger) == 0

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
    sizes = {int(event["payload"]["size_lamports"]) for event in placed}
    assert sizes == {200_000_000}, "intent size must be the budget product: 2% of 10 SOL"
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


def test_serve_refuses_when_budget_size_falls_below_minimum_trade(tmp_path: Path) -> None:
    """A tiny equity makes the budget product sub-minimum: refused, not shrunk.

    With 0.1 SOL of paper equity the per-trade product is 2_000_000
    lamports, below the production 10_000_000 minimum trade. The pipeline
    still decides, the risk engine refuses ``size_too_small`` at ACCEPTED,
    the adapter records OrderRejected, the serve journals the refusal,
    and nothing fills: the sizing follows the budget down and the limit
    refuses it, rather than the size being rounded up to the minimum.
    """
    operator_ledger = _operator_ledger(tmp_path / "operator" / "ledger.sqlite", "autonomous-paper")
    tiny = RiskBudget(paper_equity_sol="0.1")
    assert _serve(tmp_path, operator_ledger, budget=tiny) == 0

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


def _closed_position_rows(tmp_path: Path) -> tuple[list[dict], list[dict], list[dict]]:
    store = LedgerStore(tmp_path / "serve" / "ledger.sqlite")
    try:
        sells = [
            event
            for event in store.read(types=["OrderPlaced"], limit=None)
            if event["payload"].get("side") == "sell"
        ]
        closed = store.read(types=["PositionClosed"], limit=None)
        notes = store.read(types=["JournalNote"], limit=None)
    finally:
        store.close()
    return sells, closed, notes


def test_serve_closes_position_past_take_profit(tmp_path: Path) -> None:
    """Entry fill -> curve +150% -> take-profit exit fill -> position closed."""
    operator_ledger = _operator_ledger(tmp_path / "operator" / "ledger.sqlite", "autonomous-paper")
    exits = ExitsSettings(stop_loss_poll_seconds=0.0)
    assert (
        _serve(
            tmp_path,
            operator_ledger,
            exits=exits,
            logs_replies=_logs_replies_take_profit,
            pump_window_s=5.0,
        )
        == 0
    )

    sells, closed, notes = _closed_position_rows(tmp_path)
    assert sells, "expected the exit cycle to place a sell"
    assert all(event.get("source") == "paper" for event in sells)
    assert closed, "expected the position to close in the ledger"
    assert any("take_profit" in str(event.get("payload", {}).get("text", "")) for event in notes), (
        "expected the serve to journal the take-profit exit"
    )


def test_serve_closes_position_past_max_hold(tmp_path: Path) -> None:
    """Entry fill -> flat curve -> max-hold exit fill -> position closed."""
    operator_ledger = _operator_ledger(tmp_path / "operator" / "ledger.sqlite", "autonomous-paper")
    exits = ExitsSettings(max_hold_seconds=1.0, stop_loss_poll_seconds=0.0)
    assert (
        _serve(
            tmp_path,
            operator_ledger,
            exits=exits,
            logs_replies=_logs_replies_max_hold,
            pump_window_s=6.0,
        )
        == 0
    )

    sells, closed, notes = _closed_position_rows(tmp_path)
    assert sells, "expected the exit cycle to place a sell"
    assert closed, "expected the position to close in the ledger"
    assert any("max_hold" in str(event.get("payload", {}).get("text", "")) for event in notes), (
        "expected the serve to journal the max-hold exit"
    )


def test_serve_blind_flattens_quiet_position(tmp_path: Path) -> None:
    """Entry fill -> the mint goes quiet -> blind flatten closes it.

    The bought mint never trades again after the fill, so the exit rules
    have no quote to price it with; the second mint's flat trades keep
    the exit cycle running past the test's 2 s blind window. The cycle's
    blind pass closes the position at last good (reason blind_flatten)
    and journals it, instead of the position stranding open -- in the
    live desk that stranding is what made the risk engine refuse every
    later buy as data_stale.
    """
    operator_ledger = _operator_ledger(tmp_path / "operator" / "ledger.sqlite", "autonomous-paper")
    exits = ExitsSettings(stop_loss_poll_seconds=0.0)
    assert (
        _serve(
            tmp_path,
            operator_ledger,
            limits=EngineLimits(blind_max_s=2.0),
            exits=exits,
            logs_replies=_logs_replies_blind,
            portal_replies=_portal_replies_two,
            pump_window_s=9.0,
        )
        == 0
    )

    _sells, closed, notes = _closed_position_rows(tmp_path)
    assert closed, "expected the blind pass to close the quiet position"
    assert all(event["payload"].get("reason") == "blind_flatten" for event in closed)
    journaled = any(
        "blind_flatten" in str(event.get("payload", {}).get("text", "")) for event in notes
    )
    assert journaled, "expected the serve to journal the blind flatten"


def test_serve_marks_held_position_and_trades_beside_it(tmp_path: Path) -> None:
    """Marks land for a held position; two more buys fill beside it; a fourth is refused.

    Four mints break out in turn. The first fills and is held; the exit
    cycle's marks pass prices it from the rpc ticks through the widened
    paper-mark gate, so the risk engine's data_stale step no longer
    refuses every later buy: the second and third breakouts fill beside
    the held position (flat repeats between the breakouts let the fills
    settle and the marks land), and the fourth meets the
    max-open-positions limit (3) and is refused. Before the widening
    this serve wrote no MarkToMarket rows at all and refused the second
    buy as data_stale.
    """
    operator_ledger = _operator_ledger(tmp_path / "operator" / "ledger.sqlite", "autonomous-paper")
    exits = ExitsSettings(stop_loss_poll_seconds=0.0)
    assert (
        _serve(
            tmp_path,
            operator_ledger,
            exits=exits,
            logs_replies=_logs_replies_four_mints,
            portal_replies=_portal_replies_four,
            pump_window_s=12.0,
        )
        == 0
    )

    store = LedgerStore(tmp_path / "serve" / "ledger.sqlite")
    try:
        marks = store.read(types=["MarkToMarket"], limit=None)
        opened = store.read(types=["PositionOpened"], limit=None)
        rejected = store.read(types=["OrderRejected"], limit=None)
        notes = store.read(types=["JournalNote"], limit=None)
    finally:
        store.close()

    assert marks, "expected MarkToMarket rows for the held position from rpc ticks"
    marked_mints: set[str] = set()
    for event in marks:
        marked_mints |= set(json.loads(str(event["payload"]["prices_json"])).keys())
    assert _MINT in marked_mints

    opened_mints = {event["payload"]["mint"] for event in opened}
    assert opened_mints == {_MINT, _MINT2, _MINT3}, (
        "the second and third buys must fill beside the held first position"
    )
    assert any(event["payload"].get("reason") == "max_open_positions" for event in rejected) or any(
        "max_open_positions" in str(event.get("payload", {}).get("text", "")) for event in notes
    ), "expected the fourth buy to be refused max_open_positions"


def _operator_rows(path: Path, *rows: tuple[str, dict[str, object]]) -> None:
    store = LedgerStore(path)
    try:
        for index, (kind, payload) in enumerate(rows):
            store.append(
                ts_utc=format_ts_utc(WallClock().now()),
                source="paper",
                correlation_id="serve-trading-test",
                idempotency_key=f"stop-{index}",
                type=kind,
                payload={"source": "paper", **payload},
            )
    finally:
        store.close()


def test_operator_kill_latch_blocks_the_serve_buy(tmp_path: Path) -> None:
    operator_ledger = _operator_ledger(tmp_path / "operator" / "ledger.sqlite", "autonomous-paper")
    latch = tmp_path / "desk" / "KILLSWITCH"
    latch.parent.mkdir()
    latch.write_text("stop now", encoding="utf-8")

    assert _serve(tmp_path, operator_ledger) == 0

    store = LedgerStore(tmp_path / "serve" / "ledger.sqlite")
    try:
        opened = store.read(types=["PositionOpened"], limit=None)
        kills = store.read(types=["KillSwitchSet"], limit=None)
    finally:
        store.close()
    assert opened == []
    assert kills and kills[0]["payload"]["reason"] == "stop now"


def test_operator_halt_row_refuses_the_serve_buy(tmp_path: Path) -> None:
    operator_ledger = _operator_ledger(tmp_path / "operator" / "ledger.sqlite", "autonomous-paper")
    _operator_rows(
        operator_ledger,
        (
            "HaltSet",
            {
                "reason": "drawdown",
                "detail": "test",
                "equity_lamports": 1,
                "day_start_equity_lamports": 1,
                "set_by": "risk_engine",
            },
        ),
    )

    assert _serve(tmp_path, operator_ledger) == 0

    store = LedgerStore(tmp_path / "serve" / "ledger.sqlite")
    try:
        placed = store.read(types=["OrderPlaced"], limit=None)
        notes = store.read(types=["JournalNote"], limit=None)
    finally:
        store.close()
    assert placed == []
    assert any("operator halt: drawdown" in str(e["payload"].get("text", "")) for e in notes)


def test_operator_clear_releases_the_serve_ledger_kill(tmp_path: Path) -> None:
    operator_path = tmp_path / "operator" / "ledger.sqlite"
    operator_path.parent.mkdir()
    latch = tmp_path / "desk" / "KILLSWITCH"
    clock = WallClock()
    store = LedgerStore(tmp_path / "serve.sqlite")
    operator = LedgerStore(operator_path)
    try:
        latch.parent.mkdir()
        latch.write_text("stop now", encoding="utf-8")
        serve_switch = KillSwitch(clock, store=store, killswitch_path=latch)
        serve_switch.observe(ts_utc=format_ts_utc(clock.now() - 60.0))
        latch.unlink()

        feed_loop._mirror_operator_clear(store, clock, operator_path, latch)
        assert serve_switch.poll().active, "a removed latch alone is not a clear"

        approval = ApprovalRecord(
            id="apr-01J00000000000000000000000",
            kind="killswitch_clear",
            approved_by="human:Ove",
            raw_message="all clear",
            at=datetime.now(UTC),
        )
        KillSwitch(clock, store=operator).request_clear(
            approval, "all clear", ts_utc=format_ts_utc(clock.now())
        )
        feed_loop._mirror_operator_clear(store, clock, operator_path, latch)
        assert not serve_switch.poll().active
    finally:
        operator.close()
        store.close()


def test_kill_flatten_closes_a_position_on_a_silent_feed(tmp_path: Path) -> None:
    """The latch turns to FLATTEN after the fill, and no further tick arrives."""
    operator_ledger = _operator_ledger(tmp_path / "operator" / "ledger.sqlite", "autonomous-paper")
    latch = tmp_path / "desk" / "KILLSWITCH"
    latch.parent.mkdir()

    def logs_replies(frame: dict[str, object]) -> list[dict[str, object]]:
        # The breakout pair and nothing after it.
        return _logs_replies(frame)[:3]

    # The pair lands by 1.2 s; the latch is written well after the fill.
    engage = threading.Timer(3.0, latch.write_text, args=("FLATTEN test",))
    engage.start()
    try:
        assert _serve(tmp_path, operator_ledger, logs_replies=logs_replies, pump_window_s=6.0) == 0
    finally:
        engage.cancel()

    _sells, closed, _notes = _closed_position_rows(tmp_path)
    assert [event["payload"]["reason"] for event in closed] == ["kill_flatten"]


def test_max_hold_exits_on_a_silent_feed(tmp_path: Path) -> None:
    """No tick after the fill: the timer alone fires the max-hold exit."""
    operator_ledger = _operator_ledger(tmp_path / "operator" / "ledger.sqlite", "autonomous-paper")
    exits = ExitsSettings(max_hold_seconds=2.0, stop_loss_poll_seconds=0.0)

    def logs_replies(frame: dict[str, object]) -> list[dict[str, object]]:
        return _logs_replies(frame)[:3]

    assert (
        _serve(
            tmp_path,
            operator_ledger,
            exits=exits,
            logs_replies=logs_replies,
            pump_window_s=6.0,
        )
        == 0
    )

    sells, closed, notes = _closed_position_rows(tmp_path)
    assert sells and closed
    assert any("max_hold" in str(event["payload"].get("text", "")) for event in notes)


def test_operator_autonomy_defaults_without_creating_the_ledger(tmp_path: Path) -> None:
    absent = tmp_path / "nope" / "ledger.sqlite"
    assert feed_loop._operator_autonomy(absent) == "manual-ticket"
    assert not absent.exists()

    ledger = _operator_ledger(tmp_path / "op" / "ledger.sqlite", "autonomous-paper")
    assert feed_loop._operator_autonomy(ledger) == "autonomous-paper"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__]))
