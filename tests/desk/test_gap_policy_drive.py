"""Segmented replay drive (BT-11 gap policy) at the supervisor layer.

``run_once_replay(gap_policy=True)`` drives the fixture timeline segment by
segment: open positions flatten at each gap under the policy haircut, and
entries stay refused through the post-gap cooldown. These tests pin that
drive directly (the evaluation-layer composition is pinned in
tests/backtest/test_gap_policy_replay.py). The default drive is unchanged:
the same tape without the opt-in fails the silence budget.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from pumpgrok.backtest.gaps import flatten_at_gaps
from pumpgrok.config.settings import FilterSettings
from pumpgrok.core.errors import DataStale
from pumpgrok.execution.fees import PAPER_DEFAULT_FEE_MODEL
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import parse_ts_utc
from pumpgrok.supervisor.scheduler import run_once_replay

SEED = 20260101
MINT_A = "SmokeMintAAAA1111111111111111111111111111111"
MINT_B = "SmokeMintBBBB2222222222222222222222222222222"


def _tick(
    ts: str,
    mint: str,
    *,
    s: int,
    t: int,
    buyers: int | None = None,
) -> dict[str, object]:
    event: dict[str, object] = {
        "ts_utc": ts,
        "kind": "tick",
        "mint": mint,
        "S": s,
        "T": t,
        "complete": False,
        "source": "rest",
    }
    if buyers is not None:
        event.update(
            {
                "name": "Smoke Token",
                "image_uri": "fixture://smoke/token.png",
                "created_ts_utc": "2025-12-31T23:30:00.000Z",
                "unique_buyers": buyers,
            }
        )
    return event


def _write_dataset(root: Path, name: str, events: list[dict[str, object]]) -> Path:
    dataset = root / name
    dataset.mkdir(parents=True)
    files = {"events.jsonl": "".join(json.dumps(event) + "\n" for event in events)}
    manifest = {
        "dataset": name,
        "recorded_from_utc": events[0]["ts_utc"],
        "recorded_to_utc": events[-1]["ts_utc"],
        "seed_hint": SEED,
        "sources": {"rest": "hand-authored"},
        "sha256": {
            filename: hashlib.sha256(data.encode("utf-8")).hexdigest()
            for filename, data in files.items()
        },
        "notes": "synthetic gap-drive test dataset",
    }
    for filename, data in files.items():
        (dataset / filename).write_text(data, encoding="utf-8")
    (dataset / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return dataset


def _gapped_dataset(root: Path) -> Path:
    """Mint A opens in segment 1; a 190 s silence; mint B probes the cooldown."""
    return _write_dataset(
        root,
        "gapdrive",
        [
            _tick(
                "2026-01-01T00:00:00.000Z",
                MINT_A,
                s=30_000_000_000,
                t=500_000_000_000_000,
                buyers=12,
            ),
            _tick(
                "2026-01-01T00:00:10.000Z",
                MINT_A,
                s=30_100_000_000,
                t=500_500_000_000_000,
                buyers=13,
            ),
            _tick("2026-01-01T00:03:20.000Z", MINT_A, s=30_200_000_000, t=501_000_000_000_000),
            _tick(
                "2026-01-01T00:03:30.000Z",
                MINT_B,
                s=28_000_000_000,
                t=480_000_000_000_000,
                buyers=12,
            ),
            _tick("2026-01-01T00:03:50.000Z", MINT_A, s=30_300_000_000, t=501_500_000_000_000),
            _tick("2026-01-01T00:04:20.000Z", MINT_B, s=28_050_000_000, t=480_250_000_000_000),
            _tick(
                "2026-01-01T00:04:50.000Z",
                MINT_B,
                s=28_100_000_000,
                t=480_500_000_000_000,
                buyers=13,
            ),
            _tick("2026-01-01T00:05:10.000Z", MINT_A, s=30_400_000_000, t=502_000_000_000_000),
        ],
    )


def _rows(ledger: Path) -> list[dict[str, Any]]:
    store = LedgerStore(ledger)
    try:
        assert store.verify() is True
        return store.read(limit=None)
    finally:
        store.close()


def _payloads(rows: list[dict[str, Any]], row_type: str) -> list[dict[str, Any]]:
    return [row["payload"] for row in rows if row["type"] == row_type]


def test_drive_flattens_open_position_at_the_gap(tmp_path: Path) -> None:
    """Segment boundary: the held position closes at the gap, haircut applied."""
    dataset = _gapped_dataset(tmp_path)
    ledger = tmp_path / "drive.sqlite"
    result = run_once_replay(
        dataset, FilterSettings(), seed=SEED, ledger_path=ledger, gap_policy=True
    )

    rows = _rows(ledger)
    opened = [p for p in _payloads(rows, "PositionOpened") if p["mint"] == MINT_A]
    assert opened, "mint A must open in segment 1"
    closed = [
        row
        for row in rows
        if row["type"] == "PositionClosed"
        and row["payload"]["mint"] == MINT_A
        and row["payload"]["reason"] == "gap_flatten"
    ]
    assert len(closed) == 1
    close = closed[0]
    close_ts = parse_ts_utc(close["ts_utc"])
    assert (
        parse_ts_utc("2026-01-01T00:00:10.000Z")
        <= close_ts
        < parse_ts_utc("2026-01-01T00:03:20.000Z")
    )
    marks = [row for row in rows if row["type"] == "MarkToMarket" and row["seq"] < close["seq"]]
    last_mark = json.loads(marks[-1]["payload"]["prices_json"])[MINT_A]["mtm_lamports"]
    expected = flatten_at_gaps(last_mark - PAPER_DEFAULT_FEE_MODEL.network_cost())
    assert close["payload"]["proceeds_lamports"] == expected
    assert any(
        trade.side == "sell" and trade.mint == MINT_A and trade.rule == "gap_flatten"
        for trade in result.trades
    )


def test_drive_honours_the_post_gap_cooldown(tmp_path: Path) -> None:
    """A candidate inside the cooldown is refused; a later one is placed."""
    dataset = _gapped_dataset(tmp_path)
    ledger = tmp_path / "drive.sqlite"
    result = run_once_replay(
        dataset, FilterSettings(), seed=SEED, ledger_path=ledger, gap_policy=True
    )

    refused = [
        trade
        for trade in result.trades
        if trade.side == "buy" and trade.mint == MINT_B and trade.outcome == "rejected"
    ]
    assert [trade.reason for trade in refused] == ["gap_cooldown"]
    rows = _rows(ledger)
    assert len([p for p in _payloads(rows, "OrderPlaced") if p["mint"] == MINT_B]) == 1
    assert len([p for p in _payloads(rows, "PositionOpened") if p["mint"] == MINT_B]) == 1


def test_drive_segments_a_quiet_tape_without_closes(tmp_path: Path) -> None:
    """A gapped tape with nothing open completes with no closes at all."""
    dataset = _write_dataset(
        tmp_path,
        "gapquiet",
        [
            _tick("2026-01-01T00:00:00.000Z", MINT_A, s=42_100_000_000, t=764_608_076_000_000),
            _tick("2026-01-01T00:00:10.000Z", MINT_A, s=42_350_000_000, t=764_610_000_000_000),
            _tick("2026-01-01T00:03:20.000Z", MINT_A, s=42_500_000_000, t=764_612_000_000_000),
            _tick("2026-01-01T00:03:30.000Z", MINT_A, s=42_600_000_000, t=764_614_000_000_000),
        ],
    )
    ledger = tmp_path / "drive.sqlite"
    result = run_once_replay(
        dataset, FilterSettings(), seed=SEED, ledger_path=ledger, gap_policy=True
    )
    assert result.events_read == 4
    rows = _rows(ledger)
    assert _payloads(rows, "PositionClosed") == []
    assert not any(trade.rule == "gap_flatten" for trade in result.trades)


def test_default_drive_still_refuses_the_gapped_tape(tmp_path: Path) -> None:
    """Without the opt-in, the drive keeps the silence-budget refusal."""
    dataset = _gapped_dataset(tmp_path)
    with pytest.raises(DataStale, match="silence budget"):
        run_once_replay(dataset, FilterSettings(), seed=SEED, ledger_path=tmp_path / "s.sqlite")
