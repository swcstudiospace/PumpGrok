"""Cross-check entry timing and accounting against the actual paper ledger."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from pumpgrok.backtest.profile import PaperLimits
from pumpgrok.backtest.strategy_run import DEFAULTS, run_strategy
from pumpgrok.cli import main
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import format_ts_utc, parse_ts_utc
from pumpgrok.upgrade.params import ParamSet

START = parse_ts_utc("2026-10-15T00:00:00Z")


def _fixture(root: Path) -> Path:
    directory = root / "paired"
    directory.mkdir()
    events = []
    for offset in range(0, 101, 10):
        for mint in ("A" * 32, "B" * 32):
            events.append(
                {
                    "kind": "tick",
                    "mint": mint,
                    "name": "test",
                    "image_uri": "fixture://paired",
                    "ts_utc": format_ts_utc(START + offset),
                    "created_ts_utc": format_ts_utc(START - 180),
                    "S": 31_000_000_000,
                    "T": 900_000_000_000_000,
                    "unique_buyers": 10 + offset,
                    "buy_lamports": 10_000,
                    "sell_lamports": 0,
                    "curve_progress": offset / 1000,
                    "complete": False,
                }
            )
    raw = b"".join(json.dumps(event).encode() + b"\n" for event in events)
    (directory / "events.jsonl").write_bytes(raw)
    (directory / "manifest.json").write_text(
        json.dumps(
            {
                "dataset": "paired",
                "recorded_from_utc": format_ts_utc(START),
                "recorded_to_utc": format_ts_utc(START + 100),
                "seed_hint": 7,
                "provenance": "synthetic",
                "sha256": {"events.jsonl": hashlib.sha256(raw).hexdigest()},
            }
        )
    )
    return directory


def test_two_signals_two_tickets_two_exits_and_net_of_fees(tmp_path: Path) -> None:
    fixture = _fixture(tmp_path)
    ledger = tmp_path / "replay.sqlite"
    params = ParamSet(exits={"max_hold_seconds": 20})
    result = run_strategy(fixture, "trade_flow_imbalance", ledger_path=ledger, params=params)
    assert result.entries == result.closed == len(result.intents) == 2
    assert result.open_positions == result.wins == 0
    store = LedgerStore(ledger)
    try:
        fills = store.read(types=["FillRecorded"], limit=None)
        orders = store.read(types=["OrderPlaced"], limit=None)
        assert len(fills) == len(orders) == 4
        assert len({r["payload"]["ticket_id"] for r in orders}) == 2
        assert all(r["source"] == "replay" for r in fills)
        assert min(parse_ts_utc(r["ts_utc"]) for r in orders) >= START + 40
        assert result.net_lamports == sum(r["payload"]["cash_delta_lamports"] for r in fills) < 0
        assert store.verify()
    finally:
        store.close()
    assert run_strategy(fixture, "trade_flow_imbalance", params=params) == result
    with pytest.raises(ValueError, match="fresh ledger"):
        run_strategy(fixture, "trade_flow_imbalance", ledger_path=ledger)


def test_single_signal_at_end_has_no_fill(tmp_path: Path) -> None:
    params = ParamSet(strategy={"bonding_curve_momentum": {"window_seconds": 100}})
    result = run_strategy(_fixture(tmp_path), "bonding_curve_momentum", params=params)
    assert len(result.intents) == 2
    assert not result.entries and not result.net_lamports


def test_paper_comparison_lists_seven_runs(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["backtest", "--mode", "paper", "--fixture", "smoke", "--strategy", "compare"]) == 0
    out = capsys.readouterr().out
    assert "trials=7" in out and "venue_fee_bps: 100" in out
    for sid in DEFAULTS:
        assert f"\n{sid} " in out
    assert "trade_flow_imbalance 0 0 0 0 0 0 0" in out


def test_paper_spacing_across_midnight_and_profile_validation(tmp_path: Path) -> None:

    profile = PaperLimits(max_trades_per_day=10, min_signal_spacing_seconds=8640)
    keep, next_at = profile.select([86390, 86395])
    assert keep == [0]
    assert profile.select([86400, 95030, 95031], next_at=next_at)[0] == [1]
    with pytest.raises(ValueError, match="unsorted"):
        profile.select([10, 1])
    with pytest.raises(ValueError):
        PaperLimits(max_trades_per_day=21)
    with pytest.raises(ValueError):
        PaperLimits.model_validate({"min_signal_spacing_seconds": True})
    params = ParamSet(exits={"max_hold_seconds": 20, "stop_loss_poll_seconds": 5})
    result = run_strategy(_fixture(tmp_path), "trade_flow_imbalance", params=params, paper=profile)
    assert len(result.intents) == 2
    assert result.entries == result.closed == 1


def test_optimized_paper_profile_in_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        main(
            [
                "backtest",
                "--mode",
                "paper",
                "--fixture",
                "smoke",
                "--strategy",
                "combined_flow",
                "--params",
                "tests/fixtures/replay/flow/optimized.json",
            ]
        )
        == 0
    )
    assert '"max_trades_per_day":10' in capsys.readouterr().out
