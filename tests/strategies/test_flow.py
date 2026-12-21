"""Causal rolling windows, input integrity and paper-only registration."""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import pytest

from pumpgrok.risk.strategy_slice import SliceConfig, load_slice_config
from pumpgrok.strategies.allocation import Allocation
from pumpgrok.strategies.base import FLOW_IDS, StrategyContext, bounds_for, code_digest
from pumpgrok.strategies.flow import FLOW_DEFAULTS
from pumpgrok.strategies.memefilters import MemeFilter
from pumpgrok.strategies.recovery import RecoveryStore
from pumpgrok.strategies.registry import resolve_factory
from pumpgrok.strategies.runtime import StrategyRuntime
from pumpgrok.strategies.tape import Tape, Tick, load_tape


def _signals(sid: str, ticks: list[Tick]) -> list[tuple[float, str]]:
    hook = resolve_factory(sid)(FLOW_DEFAULTS[sid])
    runtime = StrategyRuntime(Tape(), {sid: hook}, Allocation(10**9, {sid: 10**9}))
    return [(tick.ts, intent.mint) for tick in ticks for intent in runtime.step(tick)]


@pytest.mark.parametrize("sid", FLOW_IDS)
def test_paper_factory_identity_bounds_and_no_funded_slice(sid: str) -> None:
    params = FLOW_DEFAULTS[sid]
    factory = resolve_factory(sid)
    hook = factory(params)
    assert hook.id == sid
    assert bounds_for(sid) == hook.BOUNDS
    assert len(code_digest(sid)) == 64
    assert hook.version_id(params) != hook.version_id({**params, "window_seconds": 15})
    assert hook.decide(StrategyContext()) is None
    assert sid not in SliceConfig().weights
    assert sid not in load_slice_config().weights
    for invalid in (
        {},
        {**params, "other": 1},
        {**params, "window_seconds": True},
        {**params, "window_seconds": 601},
    ):
        with pytest.raises(ValueError):
            factory(invalid)


def test_imbalance_excludes_left_boundary_and_buys_only_once() -> None:
    def flow(ts: int, buy: int, sell: int) -> Tick:
        return Tick(ts, "A", 1, buy_lamports=buy, sell_lamports=sell)

    # The first sell is outside (0, 30]. A 13:7 ratio is exactly +30%.
    ticks = [flow(0, 0, 9999), flow(10, 10, 0), flow(20, 0, 7), flow(30, 3, 0)]
    assert _signals("trade_flow_imbalance", ticks[:-1]) == []
    assert _signals("trade_flow_imbalance", [*ticks[:-1], flow(30, 2, 0)]) == []
    assert _signals("trade_flow_imbalance", [*ticks, flow(40, 100, 0)]) == [(30, "A")]
    interleaved = [other for t in ticks for other in (t, replace(t, mint="B"))]
    assert _signals("trade_flow_imbalance", interleaved) == [(30, "A"), (30, "B")]
    assert _signals("trade_flow_imbalance", [flow(t, 0, 0) for t in range(40)]) == []


@pytest.mark.parametrize(
    ("counts", "expected"),
    [
        ([1, 2, 3, 4, 9], [(60, "A")]),  # +2 then +6
        ([1, 2, 3, 4, 7], [(60, "A")]),  # +2 then +4
        ([1, 2, 3, 4, 6], []),  # +2 then +3
        ([1, 4, 3, 4, 9], []),  # reset
        ([1, None, 3, 4, 9], []),
    ],
)
def test_acceleration_uses_two_contiguous_windows(
    counts: list[int | None], expected: list[tuple[float, str]]
) -> None:
    ticks = [Tick(i * 15, "A", 1, buyers=n) for i, n in enumerate(counts)]
    assert _signals("buyer_acceleration", ticks) == expected


def test_curve_completion_threshold_no_price_proxy() -> None:
    start = Tick(0, "A", 1, curve_progress=0.1)
    middle = Tick(15, "A", 100, curve_progress=0.103)
    end = Tick(30, "A", 1, curve_progress=0.105)
    assert _signals("bonding_curve_momentum", [start, middle, end]) == [(30, "A")]
    for value in (None, 0.10499, 0.09, 1.0):
        changed = replace(end, curve_progress=value)
        assert _signals("bonding_curve_momentum", [start, middle, changed]) == []


@pytest.mark.parametrize("sid", FLOW_IDS)
def test_missing_inputs_and_long_gaps_reset_each_window(sid: str) -> None:
    def rich(t: int) -> Tick:
        return Tick(
            t, "A", t + 1, buyers=t * t, curve_progress=t / 100, buy_lamports=100, sell_lamports=0
        )

    assert _signals(sid, [rich(0), rich(25), rich(50), rich(75)]) == []
    assert _signals(sid, [rich(0), Tick(15, "A", 1), rich(30)]) == []


@pytest.mark.parametrize(
    "invalid",
    [
        {"buy_lamports": 1},
        {"buyers": True},
        {"buyers": -1},
        {"buy_lamports": -1, "sell_lamports": 0},
        {"curve_progress": float("nan")},
    ],
)
def test_invalid_data_fails_closed(invalid: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        Tick(0, "A", 1, **invalid)


def test_tape_and_recovery_preserve_absent_vs_zero(tmp_path: Path) -> None:
    ticks = [
        Tick(0, "A", 1),
        Tick(1, "A", 1, buyers=0, curve_progress=0.0, buy_lamports=0, sell_lamports=2),
    ]
    (tmp_path / "ticks.json").write_text(json.dumps({"ticks": [asdict(t) for t in ticks]}))
    (tmp_path / "manifest.json").write_text('{"dataset":"flow"}')
    tape = load_tape(tmp_path)
    assert tape.ticks == tuple(ticks)
    store = RecoveryStore(tmp_path / "recovery.json")
    store.save("trade_flow_imbalance", tape=tape, peaks={}, probation={})
    assert store.load("trade_flow_imbalance").ticks == tape.ticks
    admission = MemeFilter(min_unique_buyers=0, min_age_seconds=0)
    assert not admission.admits(ticks[0])
    assert admission.admits(ticks[1])


def test_combined_flow_needs_all_observations_on_the_same_window() -> None:
    # Midpoint to close has four new buyers versus two in the prior window.
    ticks = [
        Tick(
            t,
            "A",
            price,
            buyers=count,
            curve_progress=curve,
            buy_lamports=500_000_000,
            sell_lamports=100_000_000,
        )
        for t, count, price, curve in [
            (0, 1, 10000, 0.10),
            (15, 2, 10000, 0.10),
            (30, 3, 10000, 0.10),
            (45, 4, 10100, 0.101),
            (60, 7, 10350, 0.105),
        ]
    ]
    assert _signals("combined_flow", [*ticks, replace(ticks[-1], ts=75)]) == [(60, "A")]
    for bad in [
        replace(ticks[-1], buyers=6),
        replace(ticks[-1], buyers=2),
        replace(ticks[-1], price_lamports=10349),
        replace(ticks[-1], curve_progress=0.1049),
        replace(ticks[-1], buy_lamports=499_999_999),
        replace(ticks[-1], sell_lamports=900_000_000),
        replace(ticks[-1], curve_progress=1),
        replace(ticks[-1], buyers=None),
    ]:
        assert _signals("combined_flow", [*ticks[:-1], bad]) == []
