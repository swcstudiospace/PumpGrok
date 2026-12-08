"""BT-11 gap policy on the evaluation path: flatten at gaps, cooldown, metrics.

A recorded dataset with silences beyond the gap threshold used to die in
``run_replay`` with DataStale, so no candidate could be evaluated on real
recordings. These tests pin the composed behaviour of the evaluation path
(``run_once_replay(gap_policy=True)``, which ``evaluate_window`` always
selects): a position open at a gap is flattened at the last observed value
with the 500 bps haircut, entries are refused through the post-gap
cooldown, a gap with nothing open segments cleanly, and the window
evaluator scores a gapped dataset end to end. The policy is opt-in: the
default replay keeps the silence-budget refusal and the mark-staleness
model, both pinned here and in tests/replay.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from pumpgrok.backtest.evaluate import CandidateParams, EvalWindow, evaluate_window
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
    name: str = "Smoke Token",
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
                "name": name,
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
        "notes": "synthetic gap-policy test dataset",
    }
    for filename, data in files.items():
        (dataset / filename).write_text(data, encoding="utf-8")
    (dataset / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return dataset


def _gapped_dataset(root: Path) -> Path:
    """Mint A opens in segment 1; a 190 s silence; mint B probes the cooldown.

    Stamps: A evidence at 0 s and 10 s (flat curve, no exit rule fires), the
    gap, then segment 2 with ticks at most 30 s apart (the gap threshold, so
    no further segment splits): A curve-only at 200 s, B evidence at 210 s
    (inside the 60 s cooldown past the 200 s gap end), B evidence again at
    290 s (cooldown over), and a closing A tick at 310 s.
    """
    return _write_dataset(
        root,
        "gaptrade",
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


def test_position_open_at_gap_is_flattened_with_haircut(tmp_path: Path) -> None:
    """The run completes and the held position closes at the gap, haircut applied."""
    dataset = _gapped_dataset(tmp_path)
    ledger = tmp_path / "eval.sqlite"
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
    assert len(closed) == 1, "the position open at the gap must flatten exactly once"
    close = closed[0]
    # Booked at the gap: after segment 1's last tick, before segment 2 starts.
    close_ts = parse_ts_utc(close["ts_utc"])
    assert (
        parse_ts_utc("2026-01-01T00:00:10.000Z")
        <= close_ts
        < parse_ts_utc("2026-01-01T00:03:20.000Z")
    )
    # The value is the last ledger mark less the network cost, haircut by the
    # policy's 500 bps (backtest.gaps.flatten_at_gaps) — no invented price.
    marks = [row for row in rows if row["type"] == "MarkToMarket" and row["seq"] < close["seq"]]
    last_mark = json.loads(marks[-1]["payload"]["prices_json"])[MINT_A]["mtm_lamports"]
    expected = flatten_at_gaps(last_mark - PAPER_DEFAULT_FEE_MODEL.network_cost())
    assert close["payload"]["proceeds_lamports"] == expected
    # The flatten is also booked as a trade attempt on the result.
    assert any(
        trade.side == "sell" and trade.mint == MINT_A and trade.rule == "gap_flatten"
        for trade in result.trades
    )


def test_cooldown_refuses_entries_until_it_expires(tmp_path: Path) -> None:
    """A candidate inside the post-gap cooldown is refused; a later one is placed."""
    dataset = _gapped_dataset(tmp_path)
    ledger = tmp_path / "eval.sqlite"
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
    placed_b = [p for p in _payloads(rows, "OrderPlaced") if p["mint"] == MINT_B]
    assert len(placed_b) == 1, "only the post-cooldown mint B candidate may be placed"
    opened_b = [p for p in _payloads(rows, "PositionOpened") if p["mint"] == MINT_B]
    assert len(opened_b) == 1


def test_gap_with_no_open_position_segments_cleanly(tmp_path: Path) -> None:
    """A gapped tape with no trades completes with no closes and scores 0-ish."""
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
    ledger = tmp_path / "eval.sqlite"
    result = run_once_replay(
        dataset, FilterSettings(), seed=SEED, ledger_path=ledger, gap_policy=True
    )
    assert result.events_read == 4
    rows = _rows(ledger)
    assert _payloads(rows, "PositionClosed") == []
    assert not any(trade.rule == "gap_flatten" for trade in result.trades)


def test_evaluate_window_scores_a_gapped_dataset(tmp_path: Path) -> None:
    """Metrics are produced end to end: the window evaluator returns a score."""
    dataset = _gapped_dataset(tmp_path)
    ledger = tmp_path / "window.sqlite"
    net = evaluate_window(
        dataset,
        CandidateParams(),
        seed=SEED,
        ledger_path=ledger,
        window=EvalWindow(window_id="full", start_ts=0.0, end_ts=float("inf")),
    )
    assert isinstance(net, int)
    rows = _rows(ledger)
    # The window really traded: mint A opened and was gap-flattened inside it.
    assert any(
        row["type"] == "PositionClosed" and row["payload"]["reason"] == "gap_flatten"
        for row in rows
    )


def test_gapped_replay_is_deterministic(tmp_path: Path) -> None:
    """Two seeded gap-policy runs over the same dataset hash identically."""
    dataset = _gapped_dataset(tmp_path)
    first = run_once_replay(
        dataset, FilterSettings(), seed=SEED, ledger_path=tmp_path / "a.sqlite", gap_policy=True
    )
    second = run_once_replay(
        dataset, FilterSettings(), seed=SEED, ledger_path=tmp_path / "b.sqlite", gap_policy=True
    )
    assert first.events_hash == second.events_hash


def test_default_replay_still_refuses_the_gapped_dataset(tmp_path: Path) -> None:
    """Without the policy opt-in, the same dataset fails with DataStale.

    The gap policy belongs to the evaluation composition; the raw replay
    path keeps its silence-budget refusal (also pinned in tests/replay for
    run_replay itself).
    """
    dataset = _gapped_dataset(tmp_path)
    with pytest.raises(DataStale, match="silence budget"):
        run_once_replay(dataset, FilterSettings(), seed=SEED, ledger_path=tmp_path / "s.sqlite")
