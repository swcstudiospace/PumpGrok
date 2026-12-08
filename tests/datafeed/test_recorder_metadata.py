"""Recorder metadata: live-recorded ticks carry the evidence the replay filter needs.

The portal create frame carries a token's name and metadata URI; the logs
trade stream carries each buy's user. These tests compose the real feeds,
bridge and recorder over scripted frames in the shapes the live streams
genuinely send (a create payload has ``name``/``symbol``/``uri`` and no
image field, verified against the live recording) and pin that the ticks
written to events.jsonl carry that evidence: name, metadata_uri,
created_ts_utc and the distinct-buyer count at each tick. A recording made
this way then replays into real candidate attempts, while a historical
(metadata-less) recording still replays without crashing.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import random
import struct
from dataclasses import dataclass, field
from pathlib import Path

from pumpgrok.config.settings import FilterSettings
from pumpgrok.datafeed.bridge import ObservationBridge
from pumpgrok.datafeed.logs import PUMP_PROGRAM_ID, LogsFeed
from pumpgrok.datafeed.metadata import MetadataBook
from pumpgrok.datafeed.mintbook import MintBook
from pumpgrok.datafeed.portal import PortalFeed
from pumpgrok.datafeed.readonly import ReadOnlyBoundary
from pumpgrok.datafeed.resync import RollingWindowLimiter
from pumpgrok.datafeed.watchset import WatchSet
from pumpgrok.events.sources import SourceSupervisor
from pumpgrok.replay.clock import FixtureClock
from pumpgrok.replay.live_recorder import LiveRecorder, seal_directory
from pumpgrok.supervisor.scheduler import run_once_replay

START = 1_767_225_600.0  # 2026-01-01T00:00:00Z
ENDPOINT = "wss://feed.example.test/ws"
_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
URI = "https://ipfs.io/ipfs/bafkreihorseonatree"
HISTORICAL_KEYS = {"kind", "mint", "ts_utc", "S", "T", "complete", "source"}


class StepClock(FixtureClock):
    """Sleep advances virtual time immediately, as in the feed tests."""

    async def sleep(self, seconds: float) -> None:
        self.advance_to(self.now() + seconds)


def b58(raw: bytes) -> str:
    number = int.from_bytes(raw, "big")
    out = ""
    while number:
        number, rem = divmod(number, 58)
        out = _ALPHABET[rem] + out
    pad = len(raw) - len(raw.lstrip(b"\0"))
    return "1" * pad + out


def pubkey(index: int) -> tuple[bytes, str]:
    raw = bytes([index]) * 32
    return raw, b58(raw)


MINT_RAW, MINT = pubkey(1)
OTHER_RAW, OTHER = pubkey(2)
_, CREATOR = pubkey(9)
TRADE_DISC = hashlib.sha256(b"event:TradeEvent").digest()[:8]


def _u64(value: int) -> bytes:
    return struct.pack("<Q", value)


def _i64(value: int) -> bytes:
    return struct.pack("<q", value)


def encode_trade(
    *,
    mint_raw: bytes,
    user_raw: bytes,
    is_buy: bool,
    sol: int,
    token: int,
    vsol: int,
    vtok: int,
) -> bytes:
    """Borsh-encode a TradeEvent in the field order pump_events decodes."""
    text = b"swap"
    return b"".join(
        [
            TRADE_DISC,
            mint_raw,
            _u64(sol),
            _u64(token),
            b"\x01" if is_buy else b"\x00",
            user_raw,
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


def program_data(event: bytes) -> str:
    return "Program data: " + base64.b64encode(event).decode("ascii")


def logs_frame(signature: str, logs: list[str]) -> dict[str, object]:
    return {
        "jsonrpc": "2.0",
        "method": "logsNotification",
        "params": {
            "result": {
                "context": {"slot": 1},
                "value": {"signature": signature, "err": None, "logs": logs},
            },
            "subscription": 7,
        },
    }


def trade_frame(
    signature: str,
    *,
    mint_raw: bytes,
    user_raw: bytes,
    is_buy: bool,
    vsol: int,
    vtok: int,
) -> dict[str, object]:
    event = encode_trade(
        mint_raw=mint_raw,
        user_raw=user_raw,
        is_buy=is_buy,
        sol=1_000_000,
        token=1_000_000,
        vsol=vsol,
        vtok=vtok,
    )
    logs = [
        f"Program {PUMP_PROGRAM_ID} invoke [1]",
        program_data(event),
        f"Program {PUMP_PROGRAM_ID} success",
    ]
    return logs_frame(signature, logs)


def create_frame() -> dict[str, object]:
    """A portal create payload in the shape the live stream genuinely sends."""
    return {
        "signature": "SIG-CREATE",
        "mint": MINT,
        "traderPublicKey": CREATOR,
        "txType": "create",
        "initialBuy": 3_520_918.5,
        "solAmount": 0.098765431,
        "bondingCurveKey": OTHER,
        "vTokensInBondingCurve": 1_069_479_081.0,
        "vSolInBondingCurve": 30.098765431,
        "marketCapSol": 28.143388645,
        "name": "Horse on a tree",
        "symbol": "HORSE",
        "uri": URI,
        "pool": "pump",
        "is_mayhem_mode": False,
    }


class Transport:
    """Answers every read with a benign result; records nothing."""

    async def send(self, url: str, frame: dict[str, object]) -> object:
        return {"jsonrpc": "2.0", "id": frame.get("id"), "result": 1}


class ScriptedFrames:
    def __init__(self, script: list[object]) -> None:
        self._script = list(script)
        self.reconnects = 0

    async def next_frame(self) -> object:
        item = self._script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    async def reconnect(self) -> None:
        self.reconnects += 1


@dataclass
class Bus:
    events: list[object] = field(default_factory=list)

    async def publish(self, event: object) -> None:
        self.events.append(event)


@dataclass
class World:
    clock: StepClock
    supervisor: SourceSupervisor
    recorder: LiveRecorder
    portal: PortalFeed
    logs: LogsFeed
    watch: WatchSet
    dataset_dir: Path


def _world(
    tmp_path: Path,
    *,
    portal_script: list[object],
    logs_script: list[object],
    wired: bool = True,
) -> World:
    clock = StepClock(START)
    supervisor = SourceSupervisor(clock, random.Random(0), path=tmp_path / "cursor.db")
    supervisor.note_frame()
    dataset_dir = tmp_path / "recorded"
    recorder = LiveRecorder(dataset_dir, clock=clock)
    bridge = ObservationBridge(bus=Bus(), recorder=recorder)  # type: ignore[arg-type]
    boundary = ReadOnlyBoundary(endpoint=ENDPOINT, transport=Transport())
    limiter = RollingWindowLimiter(clock, limit=30, window_s=10.0)
    watch = WatchSet(max_watched_mints=4)
    metadata = MetadataBook() if wired else None
    portal = PortalFeed(
        boundary=boundary,
        frames=ScriptedFrames(portal_script),
        clock=clock,
        supervisor=supervisor,
        mintbook=MintBook(watch=watch),
        bridge=bridge,
        limiter=limiter,
        metadata=metadata,
    )
    logs = LogsFeed(
        boundary=boundary,
        frames=ScriptedFrames(logs_script),
        clock=clock,
        supervisor=supervisor,
        watch=watch,
        bridge=bridge,
        limiter=limiter,
        metadata=metadata,
    )
    return World(
        clock=clock,
        supervisor=supervisor,
        recorder=recorder,
        portal=portal,
        logs=logs,
        watch=watch,
        dataset_dir=dataset_dir,
    )


def _ticks(world: World) -> list[dict[str, object]]:
    lines = (world.dataset_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def _trade(
    signature: str,
    *,
    mint_raw: bytes,
    user_index: int,
    is_buy: bool,
    vsol: int,
    vtok: int,
) -> dict[str, object]:
    user_raw, _ = pubkey(user_index)
    return trade_frame(
        signature, mint_raw=mint_raw, user_raw=user_raw, is_buy=is_buy, vsol=vsol, vtok=vtok
    )


async def _pump_at(world: World, at: float, count: int) -> None:
    world.clock.advance_to(at)
    for _ in range(count):
        await world.logs.pump_once()


async def test_recorded_ticks_carry_create_and_buyer_evidence(tmp_path: Path) -> None:
    world = _world(
        tmp_path,
        portal_script=[create_frame()],
        logs_script=[
            _trade(
                "SIG-1",
                mint_raw=MINT_RAW,
                user_index=3,
                is_buy=True,
                vsol=20_000_000_000,
                vtok=900_000_000_000_000,
            ),
            _trade(
                "SIG-2",
                mint_raw=MINT_RAW,
                user_index=3,
                is_buy=True,
                vsol=21_000_000_000,
                vtok=890_000_000_000_000,
            ),
            _trade(
                "SIG-3",
                mint_raw=MINT_RAW,
                user_index=4,
                is_buy=True,
                vsol=22_000_000_000,
                vtok=880_000_000_000_000,
            ),
            _trade(
                "SIG-4",
                mint_raw=MINT_RAW,
                user_index=5,
                is_buy=False,
                vsol=21_500_000_000,
                vtok=885_000_000_000_000,
            ),
            _trade(
                "SIG-5",
                mint_raw=OTHER_RAW,
                user_index=3,
                is_buy=True,
                vsol=9_000_000_000,
                vtok=700_000_000_000_000,
            ),
        ],
    )
    await world.portal.pump_once()
    created_stamp = world.clock.utc_iso()
    await _pump_at(world, START + 130, 4)
    assert world.watch.admit_candidate(OTHER) is True
    await _pump_at(world, START + 140, 1)
    ticks = _ticks(world)
    mint_ticks = [tick for tick in ticks if tick["mint"] == MINT]
    assert len(mint_ticks) == 4
    for tick in mint_ticks:
        assert tick["name"] == "Horse on a tree"
        assert tick["metadata_uri"] == URI
        assert tick["created_ts_utc"] == created_stamp
        assert "image_uri" not in tick  # the stream never carried one; none is invented
    assert [tick["unique_buyers"] for tick in mint_ticks] == [1, 1, 2, 2]
    assert [tick["S"] for tick in mint_ticks] == [
        20_000_000_000,
        21_000_000_000,
        22_000_000_000,
        21_500_000_000,
    ]
    (other_tick,) = [tick for tick in ticks if tick["mint"] == OTHER]
    assert other_tick["unique_buyers"] == 1
    assert "name" not in other_tick
    assert "metadata_uri" not in other_tick
    assert "created_ts_utc" not in other_tick
    world.supervisor.close()


async def test_unwired_feeds_record_the_historical_shape(tmp_path: Path) -> None:
    world = _world(
        tmp_path,
        portal_script=[create_frame()],
        logs_script=[
            _trade(
                "SIG-1",
                mint_raw=MINT_RAW,
                user_index=3,
                is_buy=True,
                vsol=20_000_000_000,
                vtok=900_000_000_000_000,
            )
        ],
        wired=False,
    )
    await world.portal.pump_once()
    await _pump_at(world, START + 130, 1)
    (tick,) = _ticks(world)
    assert set(tick) == HISTORICAL_KEYS
    world.supervisor.close()


async def _record_attempt_dataset(tmp_path: Path) -> Path:
    frames = [
        _trade(
            f"SIG-B{index}",
            mint_raw=MINT_RAW,
            user_index=10 + index,
            is_buy=True,
            vsol=20_000_000_000 + index * 1_000_000_000,
            vtok=900_000_000_000_000 - index * 10_000_000_000_000,
        )
        for index in range(6)
    ]
    world = _world(tmp_path, portal_script=[create_frame()], logs_script=frames)
    await world.portal.pump_once()
    for index in range(6):
        await _pump_at(world, START + 130 + index * 10, 1)
    world.recorder.seal(world.portal.gaps, world.logs.gaps)
    world.supervisor.close()
    return world.dataset_dir


def test_recording_replays_into_candidate_attempts(tmp_path: Path) -> None:
    dataset_dir = asyncio.run(_record_attempt_dataset(tmp_path))
    result = run_once_replay(
        dataset_dir,
        FilterSettings(),
        seed=7,
        ledger_path=tmp_path / "replay.sqlite",
        gap_policy=True,
    )
    assert result.decision == "buy"
    assert result.reason == "ok"
    assert len(result.trades) >= 1
    assert all(trade.reason != "no_metadata" for trade in result.trades)


def test_historical_recording_replays_without_crashing(tmp_path: Path) -> None:
    dataset = tmp_path / "historical"
    dataset.mkdir()
    rows = [
        {
            "kind": "tick",
            "mint": MINT,
            "ts_utc": "2026-01-01T00:00:00.000Z",
            "S": 20_000_000_000,
            "T": 900_000_000_000_000,
            "complete": False,
            "source": "rpc",
        },
        {
            "kind": "tick",
            "mint": MINT,
            "ts_utc": "2026-01-01T00:02:10.000Z",
            "S": 21_000_000_000,
            "T": 890_000_000_000_000,
            "complete": False,
            "source": "rpc",
        },
        {
            "kind": "tick",
            "mint": MINT,
            "ts_utc": "2026-01-01T00:04:20.000Z",
            "S": 22_000_000_000,
            "T": 880_000_000_000_000,
            "complete": False,
            "source": "rpc",
        },
    ]
    (dataset / "events.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
    )
    seal_directory(
        dataset,
        recorded_from_utc=str(rows[0]["ts_utc"]),
        recorded_to_utc=str(rows[-1]["ts_utc"]),
        sources={"events.jsonl": "historical live-serve recording"},
        notes="metadata-less historical shape",
        dataset_name="historical",
    )
    result = run_once_replay(
        dataset,
        FilterSettings(),
        seed=7,
        ledger_path=tmp_path / "replay.sqlite",
        gap_policy=True,
    )
    assert result.decision == "skip"
    assert result.reason == "no_metadata"
    assert result.trades == ()
