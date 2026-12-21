"""Offline strategy replay through the desk's paper supervisor.

One-shot intents select entry times only. The next observation must pass
the existing launch filter. The replay sniper sets the same notional for
every strategy and the desk retains control of risk, fills and exits.
"""

from __future__ import annotations

import asyncio
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pumpgrok.backtest.evaluate import EvalWindow, _net_lamports, evaluate_window
from pumpgrok.backtest.gaps import entries_allowed
from pumpgrok.backtest.manifest import _resolve_dataset_dir
from pumpgrok.backtest.profile import PaperLimits
from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.core.tool import ToolInput, ToolOutput, tool
from pumpgrok.engine.pipeline import BUY, CandidateVerdict
from pumpgrok.execution.curve_math import spot_price_scaled
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.ledger.tickets import allocate_ticket
from pumpgrok.replay.clock import parse_ts_utc
from pumpgrok.replay.fixtures import FixtureDataset, event_epoch, load_dataset
from pumpgrok.strategies.allocation import Allocation
from pumpgrok.strategies.base import LEGACY_STRATEGY_ID, Intent
from pumpgrok.strategies.flow import FLOW_DEFAULTS
from pumpgrok.strategies.registry import resolve_factory
from pumpgrok.strategies.runtime import StrategyRuntime
from pumpgrok.strategies.tape import Tape, Tick
from pumpgrok.supervisor.scheduler.replay_runtime import _ReplayTrading, dataset_stamps
from pumpgrok.supervisor.scheduler.serve import _build_serve, _drive_replay_timeline
from pumpgrok.upgrade.bounds import load_bounds, validate_against_bounds
from pumpgrok.upgrade.params import ParamSet

DEFAULTS = {
    "mean_reversion": {"deviation_bps": 100},
    "momentum_breakout": {"breakout_bps": 100},
    "new_launch_sniper": {"max_age_seconds": 3600},
    **FLOW_DEFAULTS,
}
MAX_SIGNAL_AGE_S = 15


@dataclass(frozen=True)
class StrategyRunResult:
    """Net includes open marks, with closed and open counts reported separately."""

    strategy_id: str
    dataset: str
    net_lamports: int
    intents: tuple[Intent, ...] = ()
    entries: int = 0
    closed: int = 0
    wins: int = 0
    open_positions: int = 0
    rejected: int = 0


def _tick(event: dict[str, Any]) -> Tick | None:
    mint, s, t = event.get("mint"), event.get("S"), event.get("T")
    if not isinstance(mint, str) or not mint or type(s) is not int or type(t) is not int:
        return None
    if s <= 0 or t <= 0 or event.get("complete"):
        return None
    created = event.get("created_ts_utc")
    return Tick(
        ts=event_epoch(event),
        mint=mint,
        price_lamports=spot_price_scaled(s, t),
        buyers=event.get("unique_buyers"),
        created_ts=parse_ts_utc(created) if created else None,
        curve_progress=event.get("curve_progress"),
        buy_lamports=event.get("buy_lamports"),
        sell_lamports=event.get("sell_lamports"),
    )


def _signals(
    source: FixtureDataset, strategy_id: str, params: ParamSet
) -> tuple[list[Intent], list[int]]:
    factory = resolve_factory(strategy_id)
    effective = {**DEFAULTS[strategy_id], **(params.strategy or {}).get(strategy_id, {})}
    budget = 1_000_000_000
    runtime = StrategyRuntime(
        Tape(),
        {strategy_id: factory(effective)},
        Allocation(budget, {strategy_id: budget}),
        {strategy_id: effective},
    )
    pending: dict[str, float] = {}
    intents: list[Intent] = []
    indices: list[int] = []
    for index, event in enumerate(source.events):
        tick = _tick(event)
        if tick is None:
            continue
        sent = pending.get(tick.mint)
        if sent is not None and tick.ts > sent:
            del pending[tick.mint]
            if tick.ts - sent <= MAX_SIGNAL_AGE_S:
                indices.append(index)
        for intent in runtime.step(tick):
            if intent.side != "buy" or intent.mint != tick.mint:
                raise ValueError("expected a buy signal for the observed mint")
            pending[tick.mint] = tick.ts
            intents.append(intent)
    return intents, indices


def _ticket_entries(trading: _ReplayTrading, store: LedgerStore, strategy_id: str) -> None:
    """The smoke replay reuses a ticket. EXIT needs a distinct claim per position."""
    sniper = trading.place

    @tool(sniper.spec)
    async def ticketed(payload: ToolInput) -> ToolOutput:
        ticket = allocate_ticket(
            store,
            ts_utc=trading.clock.utc_iso(),
            source="replay",
            correlation_id=strategy_id,
            seat="bot-04-sniper",
            title=strategy_id,
        )
        return await sniper(
            sniper.spec.input_model.model_validate({**payload.model_dump(), "ticket_id": ticket})
        )

    trading.place = ticketed


def run_strategy(
    dataset: str | Path,
    strategy_id: str,
    *,
    seed: int = 0,
    ledger_path: str | Path | None = None,
    params: ParamSet | None = None,
    paper: PaperLimits | None = None,
) -> StrategyRunResult:
    """Use a fresh isolated ledger. Legacy screening keeps its v1 parity path."""
    directory = Path(dataset) if Path(dataset).is_dir() else _resolve_dataset_dir(str(dataset))
    source = load_dataset(directory)
    config = params or ParamSet()
    limits = paper or PaperLimits()
    validate_against_bounds(config, load_bounds())
    with tempfile.TemporaryDirectory(prefix="pumpgrok-stratrun-") as root:
        ledger = Path(ledger_path) if ledger_path is not None else Path(root) / "ledger.sqlite"
        if ledger.exists():
            raise ValueError("strategy replay requires a fresh ledger path")
        if strategy_id == LEGACY_STRATEGY_ID:
            if paper is not None:
                raise ValueError("legacy screening does not accept strategy paper limits")
            stamps = dataset_stamps(source)
            window = EvalWindow(window_id="full", start_ts=stamps[0], end_ts=stamps[-1] + 1)
            net = evaluate_window(
                directory, config.candidate(), seed=seed, ledger_path=ledger, window=window
            )
            return StrategyRunResult(strategy_id, source.manifest.dataset, net)

        intents, indices = _signals(source, strategy_id, config)
        candidate = config.candidate()
        parts = _build_serve(
            directory,
            candidate.filter_settings(),
            seed=seed,
            ledger_path=ledger,
            health_path=Path(root) / "health.json",
            exits=candidate.exits_settings(),
            budget=RiskBudget(max_trades_per_day=limits.max_trades_per_day),
            gap_policy=True,
            exit_poll_s=(config.exits or {}).get("stop_loss_poll_seconds"),
        )
        try:
            if parts.rules.events != source.events:
                raise ValueError("strategy recording changed during replay")
            trading = parts.rules.trading
            _ticket_entries(trading, parts.store, strategy_id)
            selected: list[CandidateVerdict] = [trading.candidates[i] for i in indices]
            admitted = [c for c in selected if c.verdict.decision == BUY]
            if limits.min_signal_spacing_seconds:
                admitted = [c for c in admitted if entries_allowed(c.ts, trading.gap_windows)]
                keep, _ = limits.select([c.ts for c in admitted])
                admitted = [admitted[i] for i in keep]
            trading.candidates = admitted
            outcomes = asyncio.run(
                _drive_replay_timeline(
                    parts.supervisor, dataset_stamps(source), gap_policy=True, trading=trading
                )
            )
            if any("crash" in row.values() for row in outcomes) or not parts.supervisor.ready():
                raise RuntimeError("strategy replay supervisor failed")
            if not parts.store.verify():
                raise RuntimeError("strategy replay ledger failed verification")
            closed = parts.store.read(types=["PositionClosed"], limit=None)
            entries = len(parts.store.read(types=["PositionOpened"], limit=None))
            wins = sum(row["payload"]["realized_pnl_lamports"] > 0 for row in closed)
            rejected = sum(a.outcome == "rejected" for a in trading.attempts)
        finally:
            parts.store.close()
        return StrategyRunResult(
            strategy_id,
            source.manifest.dataset,
            _net_lamports(ledger),
            tuple(intents),
            entries,
            len(closed),
            wins,
            entries - len(closed),
            rejected,
        )
