"""Replay entry points: one-shot verdicts and the fixture-timeline serve loop."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pumpgrok.backtest.gaps import segment_dataset
from pumpgrok.config.settings import ExitsSettings
from pumpgrok.core.ids import Clock
from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.engine.pipeline import BUY, evaluate_candidates
from pumpgrok.ledger.active_set import load_verified_param_set, read_active_set
from pumpgrok.ledger.paths import PAPER_LEDGER_PATH
from pumpgrok.ledger.store import LedgerInconsistent, LedgerStore
from pumpgrok.ledger.views import drawdown_fraction, equity_lamports
from pumpgrok.replay.clock import FixtureClock, WallClock, parse_ts_utc
from pumpgrok.replay.fixtures import load_dataset
from pumpgrok.replay.recorder import load_llm_records
from pumpgrok.replay.rng import make_rng
from pumpgrok.replay.runner import ReplayResult, ledger_events_hash, run_replay
from pumpgrok.risk.limits import EngineLimits
from pumpgrok.supervisor.health import HealthServer
from pumpgrok.supervisor.lifecycle import install_signal_handlers, shutdown
from pumpgrok.supervisor.metrics import Metrics
from pumpgrok.supervisor.phase_nodes import read_node, write_node
from pumpgrok.supervisor.scheduler.degraded import DegradedState, fold_latches, kill_switch_engaged
from pumpgrok.supervisor.scheduler.orders import (
    _apply_gap_policy,
    _check_cycle_rows,
    _replay_trading,
    buy_node,
)
from pumpgrok.supervisor.scheduler.replay_cycles import _replay_cycles
from pumpgrok.supervisor.scheduler.replay_runtime import (
    FIXTURE_SEAT_CADENCES,
    SERVE_PACE_S,
    dataset_stamps,
    open_replay_runtime,
)
from pumpgrok.supervisor.scheduler.supervisor import ROSTER, TICK_S, Supervisor

if TYPE_CHECKING:
    from pumpgrok.supervisor.scheduler.replay_runtime import _ReplayTrading
    from pumpgrok.upgrade.params import ParamSet

log = logging.getLogger("pumpgrok.supervisor.scheduler")


def run_once_replay(
    dataset_dir: str | Path,
    filter_cfg: Any,
    *,
    seed: int,
    ledger_path: str | Path | None = None,
    health_path: str | Path | None = None,
    roster_dir: str | Path | None = None,
    exits: ExitsSettings | None = None,
    budget: RiskBudget | None = None,
    limits: EngineLimits | None = None,
    active_set: ParamSet | None = None,
    wake_mode: str = "cadence",
    gap_policy: bool = False,
) -> ReplayResult:
    """AUTO-006: replay verdict, then one full recorded timeline, offline.

    ``run_replay`` writes the checkpoint verdict row first, so the stdout line and
    ``cycle_end`` log are unchanged. The seats then run tick by tick along the recorded
    timeline (:func:`serve_fixture_timeline`), so each BUY is judged and priced at its own
    tick and an exit rule sees every later tick in order. The sniper places BUYs and the
    exit seat sells through their granted ``exec.place``, so risk and PaperAdapter approve
    or veto each order. The result lists each attempt, the final ledger sequence, and the
    hash of the completed, verified chain.

    With ``gap_policy`` (the backtest/evaluation composition), the timeline is
    driven segment by segment under the BT-11 gap policy (``backtest.gaps``):
    a silence longer than the gap threshold splits the recording, open
    positions are flattened at the gap (last observed value, 500 bps haircut)
    before the next segment starts, and entries stay refused through the
    post-gap cooldown; the verdict stage waives its silence-budget refusal.
    The default keeps the raw behaviour: gaps beyond the silence budget fail
    the run, and a shorter silence is handled by the mark-staleness model,
    never by flattening a held position.
    """
    result = run_replay(
        dataset_dir,
        filter_cfg,
        seed=seed,
        ledger_path=ledger_path,
        active_set=active_set,
        gap_policy=gap_policy,
    )
    runtime = open_replay_runtime(
        dataset_dir,
        filter_cfg,
        seed=seed,
        ledger_path=ledger_path,
        roster_dir=roster_dir,
        exits=exits,
        budget=budget,
        limits=limits,
        active_set=active_set,
    )
    try:
        trading = _replay_trading(runtime)
        if gap_policy:
            _apply_gap_policy(trading, runtime.dataset)
        rng = make_rng(seed)
        degraded = DegradedState()
        seat_filter = filter_cfg
        if active_set is not None:
            seat_filter = active_set.candidate().filter_settings()
        cycles = _replay_cycles(
            clock=runtime.clock,
            rng=rng,
            store=runtime.store,
            risk=runtime.risk,
            degraded=degraded,
            dataset_events=list(runtime.dataset.events),
            replay_llm=load_llm_records(Path(dataset_dir)),
            dataset_name=runtime.dataset.manifest.dataset,
            filter_cfg=seat_filter,
            trading=trading,
        )
        supervisor = Supervisor(
            store=runtime.store,
            clock=runtime.clock,
            rng=rng,
            cycles=cycles,
            mode="paper",
            source="replay",
            correlation_id="desk",
            notifier=None,
            degraded=degraded,
            health_path=health_path,
            risk=runtime.risk,
            budget=budget,
            seat_cadences=FIXTURE_SEAT_CADENCES,
            wake_mode=wake_mode,
        )
        before = runtime.store.count()
        ticks = asyncio.run(
            _drive_replay_timeline(
                supervisor,
                dataset_stamps(runtime.dataset),
                gap_policy=gap_policy,
                trading=trading,
            )
        )
        for outcome in ticks:
            for seat in ROSTER:
                if outcome.get(seat) == "crash":
                    raise RuntimeError(f"seat {seat} cycle crashed")
        _check_cycle_rows(runtime.store.read(limit=None)[before:])
        if not supervisor.ready():
            raise RuntimeError("supervisor not ready after the recorded timeline")
        if not runtime.store.verify():
            raise LedgerInconsistent("replay ledger failed verification after the cycle")
        final_seq = int(runtime.store.read(limit=None)[-1]["seq"])
        events_hash = ledger_events_hash(runtime.ledger_path)
    finally:
        runtime.store.close()
    return replace(
        result,
        seq=final_seq,
        events_hash=events_hash,
        trades=tuple(trading.attempts),
    )


async def _drive_replay_timeline(
    supervisor: Supervisor,
    stamps: list[float],
    *,
    gap_policy: bool,
    trading: _ReplayTrading,
) -> list[dict[str, str]]:
    """Tick the supervisor along the recording, flattening at gaps when armed.

    Without the gap policy the timeline runs in one pass, exactly as before.
    With it, the recording is driven segment by segment (``backtest.gaps``)
    and every open position is flattened at each gap crossing before the
    next segment starts, so no position is carried across a silence.
    """
    if not gap_policy:
        return await serve_fixture_timeline(supervisor, stamps, hold=False, heartbeats=False)
    driven: list[dict[str, str]] = []
    segments = segment_dataset(stamps)
    for index, segment in enumerate(segments):
        segment_stamps = [stamp for stamp in stamps if segment.start_ts <= stamp <= segment.end_ts]
        driven.extend(
            await serve_fixture_timeline(supervisor, segment_stamps, hold=False, heartbeats=False)
        )
        if index < len(segments) - 1 and trading.gap_flatten is not None:
            await trading.gap_flatten()
    return driven


async def serve_fixture_timeline(
    supervisor: Supervisor,
    stamps: Sequence[float],
    *,
    pace: Clock | None = None,
    pace_s: float = 0.0,
    hold: bool = False,
    heartbeats: bool = True,
    resume_after: float | None = None,
    rules_reload: Callable[[], None] | None = None,
) -> list[dict[str, str]]:
    """Advance the fixture clock along the recording and tick the supervisor at each tick.

    Each recorded tick is one supervisor tick at its own time, so a BUY is judged and
    priced at its own tick and an exit rule sees every later tick in order. A tick the
    clock has already passed (an order's latency moved it on) is skipped, never replayed
    backwards. ``resume_after``, when given, is the last stamp a resumed ledger already
    holds: a tick at or before it is skipped, so a restart does not run completed ticks.
    With ``hold`` the clock then keeps stepping at the tick cadence until the
    supervisor is stopped, so a serve stays up after its recording ends. ``pace_s`` real
    seconds separate steps (zero for a one-shot run), waited on the injected ``pace`` clock
    (a ``WallClock`` in serve, so production keeps real time; never ``asyncio.sleep``).
    ``rules_reload``, when given, runs once at each tick boundary, after the tick. Returns each
    recorded tick's outcomes.
    """
    clock = supervisor.clock
    if not isinstance(clock, FixtureClock):
        raise RuntimeError("a fixture timeline needs the fixture clock")
    ticks: list[dict[str, str]] = []
    for at in stamps:
        if at < clock.now() or (resume_after is not None and at <= resume_after):
            continue
        clock.advance_to(at)
        ticks.append(await supervisor.tick_once(heartbeats=heartbeats))
        _tick_boundary(rules_reload)
        if pace_s > 0 and pace is not None:
            await pace.sleep(pace_s)
        if supervisor.stopped:
            return ticks
    if not hold:
        return ticks
    while not supervisor.stopped:
        clock.advance_to(clock.now() + TICK_S)
        await supervisor.tick_once(heartbeats=heartbeats)
        _tick_boundary(rules_reload)
        if pace_s > 0 and pace is not None:
            await pace.sleep(pace_s)
    return ticks


def _tick_boundary(rules_reload: Callable[[], None] | None) -> None:
    """Between two ticks: reload the candidates so a human-applied promotion takes effect next."""
    if rules_reload is not None:
        rules_reload()


@dataclass(frozen=True)
class _ServeParts:
    """One serve build: the supervisor, its metrics and store, and the rule reload."""

    supervisor: Supervisor
    metrics: Metrics
    store: LedgerStore
    rules: _ServeRules
    resumed_at: float | None


def _resume_stamp(store: LedgerStore) -> float | None:
    """Epoch of the last timeline row in the ledger, or None when it holds none.

    Row 1 is the checkpoint verdict ``run_replay`` appends. It is stamped at the recording's
    last stamp, so it is not a timeline row. Sequence numbers run 1..count with no gaps, so
    the last timeline row is the one at ``seq == count``.
    """
    count = store.count()
    if count < 2:
        return None
    tail = store.read(since_seq=count, limit=None)
    return parse_ts_utc(str(tail[-1]["ts_utc"]))


@dataclass
class _ServeRules:
    """Sniper candidates, reloaded from the operator ledger's active set at tick boundaries.

    ``loaded`` is the active-set hash the running candidates were built from. ``reload`` reads
    the operator ledger, the one ``apply_candidate`` records promotions to and startup reads
    with ``operator_active_set``. The replay ledger never holds the active set, so reading it
    would miss every promotion. ``reload`` changes nothing until the operator ledger names
    another set, and it never creates that ledger. It then judges the recording again under
    that set's filter. Candidate indices follow the recording, so the placed marks stay valid.
    Every candidate at or before the current tick is marked placed: a reload never buys a past
    tick, and a later tick is judged under the new filter.
    """

    events: Sequence[Mapping[str, Any]]
    trading: _ReplayTrading
    clock: Clock
    loaded: str | None

    def reload(self) -> None:
        if not PAPER_LEDGER_PATH.exists():
            return
        operator = LedgerStore(str(PAPER_LEDGER_PATH))
        try:
            active = read_active_set(operator)
            if active is None or active == self.loaded:
                return
            param_set = load_verified_param_set(operator, active)
        finally:
            operator.close()
        candidates = evaluate_candidates(self.events, param_set.candidate().filter_settings())
        now = self.clock.now()
        self.trading.candidates = candidates
        self.trading.attempted.update(i for i, c in enumerate(candidates) if c.ts <= now)
        if self.trading.exits is not None:
            self.trading.exits.reload_exits(param_set.candidate().exits_settings())
        self.loaded = active


def _restore_attempts(
    trading: _ReplayTrading, store: LedgerStore, resumed_at: float | None
) -> None:
    """Keep every already-decided BUY ineligible on a resumed timeline.

    A candidate is decided when the ledger holds its OrderPlaced row (same mint and stamp),
    when its phase node exists, or when the timeline already passed it. A claim the last
    process never finished, and a passed candidate with no record, become ``held`` nodes
    with the reason: neither is bought at the later clock, and neither vanishes.
    """
    placed: set[tuple[str, float]] = set()
    for row in store.read(types=["OrderPlaced"], limit=None):
        payload = row.get("payload") or {}
        if payload.get("side") == "buy":
            placed.add((str(payload.get("mint", "")), parse_ts_utc(str(row["ts_utc"]))))
    for index, candidate in enumerate(trading.candidates):
        if candidate.verdict.decision != BUY:
            continue
        was_placed = (candidate.token.mint, candidate.ts) in placed
        node_id = buy_node(candidate.token.mint, candidate.ts)
        node = read_node(store, node_id)
        passed = resumed_at is not None and candidate.ts <= resumed_at
        if node is not None and node["phase"] == "active":
            write_node(
                store,
                node_id,
                "landed" if was_placed else "held",
                reason="order_recorded" if was_placed else "interrupted",
            )
        elif node is None and passed and not was_placed:
            write_node(store, node_id, "held", reason="passed_before_resume")
        if was_placed or passed or node is not None:
            trading.attempted.add(index)


def _build_serve(
    dataset_dir: str | Path,
    filter_cfg: Any,
    *,
    seed: int,
    clock: Clock | None = None,
    ledger_path: str | Path | None = None,
    health_path: str | Path | None = None,
    exits: ExitsSettings | None = None,
    budget: RiskBudget | None = None,
    limits: EngineLimits | None = None,
    active_set: ParamSet | None = None,
    wake_mode: str = "cadence",
    gap_policy: bool = False,
    exit_poll_s: float | None = None,
) -> _ServeParts:
    """Build the serve parts over a replayed ledger; see :func:`build_serve_replay`.

    The recording drives EXIT on every tick unless the caller opts into a
    minimum interval. The gap-policy caller must also segment the timeline
    and flatten at crossings, as in ``_drive_replay_timeline``.
    """
    if exit_poll_s is not None and (not math.isfinite(exit_poll_s) or exit_poll_s <= 0):
        raise ValueError("exit_poll_s must be finite and positive")
    run_replay(
        dataset_dir,
        filter_cfg,
        seed=seed,
        ledger_path=ledger_path,
        active_set=active_set,
        resume_existing=True,
        gap_policy=gap_policy,
    )
    runtime = open_replay_runtime(
        dataset_dir,
        filter_cfg,
        seed=seed,
        ledger_path=ledger_path,
        clock=clock,
        exits=exits,
        budget=budget,
        limits=limits,
        active_set=active_set,
    )
    store = runtime.store
    try:
        resumed_at = _resume_stamp(store)
        # A fresh ledger's last row is a setup row stamped at the recording's start, so only
        # a later stamp shows that an earlier process ran the timeline.
        ran_until: float | None = None
        if (
            resumed_at is not None
            and isinstance(runtime.clock, FixtureClock)
            and resumed_at > runtime.clock.now()
        ):
            runtime.clock.advance_to(resumed_at)
            ran_until = resumed_at
        trading = _replay_trading(runtime)
        if gap_policy:
            _apply_gap_policy(trading, runtime.dataset)
        _restore_attempts(trading, store, ran_until)
        degraded = DegradedState()
        seat_filter = filter_cfg
        if active_set is not None:
            seat_filter = active_set.candidate().filter_settings()
        cycles = _replay_cycles(
            clock=runtime.clock,
            rng=make_rng(seed),
            store=store,
            risk=runtime.risk,
            degraded=degraded,
            dataset_events=list(runtime.dataset.events),
            replay_llm=load_llm_records(Path(dataset_dir)),
            dataset_name=runtime.dataset.manifest.dataset,
            filter_cfg=seat_filter,
            trading=trading,
        )

        def _snapshot() -> dict[str, Any]:
            """Scrape-time gauges, read from the same ledger folds as the health body."""
            try:
                seq = store.count()
            except Exception:
                seq = 0
            snap: dict[str, Any] = {"ledger_seq": seq, "kill_switch": kill_switch_engaged(store)}
            try:
                latches = fold_latches(store)
                state = supervisor.fold_ledger(supervisor.clock.now())
            except Exception as exc:
                log.warning("metrics state unavailable: %s", exc)
                return snap
            snap["breakers"] = dict(latches.breakers)
            snap["equity_lamports"] = equity_lamports(state)
            snap["drawdown_pct"] = float(drawdown_fraction(state)) * 100.0
            return snap

        metrics = Metrics(snapshot=_snapshot, event_mode=wake_mode == "event")
        supervisor = Supervisor(
            store=store,
            clock=runtime.clock,
            rng=make_rng(seed),
            cycles=cycles,
            mode="paper",
            source="replay",
            correlation_id="desk",
            notifier=None,
            degraded=degraded,
            health_path=health_path,
            risk=runtime.risk,
            budget=budget,
            cycle_observer=metrics.observe,
            seat_cadences=FIXTURE_SEAT_CADENCES,
            fixture_exit_poll_s=exit_poll_s,
            wake_mode=wake_mode,
        )
        rules = _ServeRules(
            events=runtime.dataset.events,
            trading=trading,
            clock=runtime.clock,
            loaded=active_set.content_hash if active_set is not None else None,
        )
    except Exception:
        store.close()
        raise
    return _ServeParts(
        supervisor=supervisor,
        metrics=metrics,
        store=store,
        rules=rules,
        resumed_at=resumed_at,
    )


def build_serve_replay(
    dataset_dir: str | Path,
    filter_cfg: Any,
    *,
    seed: int,
    clock: Clock | None = None,
    ledger_path: str | Path | None = None,
    health_path: str | Path | None = None,
    exits: ExitsSettings | None = None,
    budget: RiskBudget | None = None,
    limits: EngineLimits | None = None,
    active_set: ParamSet | None = None,
    wake_mode: str = "cadence",
) -> tuple[Supervisor, Metrics, LedgerStore]:
    """Construct the D1 serve supervisor over a replayed ledger.

    Runs ``run_replay`` once, resuming the ledger a previous start wrote so the
    persisted trailing-stop peaks survive a restart (a missing ledger is built fresh).
    It then wires the ten offline seat cycles from ``_replay_cycles`` with
    ``source="replay"`` so the health body carries ``ledger_source=replay`` (never
    live data). A resumed ledger that already holds timeline rows starts the clock at the
    last of them, so the serve continues its timeline. The returned store stays open; the
    caller closes it after the serve loop.
    """
    parts = _build_serve(
        dataset_dir,
        filter_cfg,
        seed=seed,
        clock=clock,
        ledger_path=ledger_path,
        health_path=health_path,
        exits=exits,
        budget=budget,
        limits=limits,
        active_set=active_set,
        wake_mode=wake_mode,
    )
    return parts.supervisor, parts.metrics, parts.store


async def _finish_serve(
    supervisor: Supervisor,
    server: HealthServer,
    store: LedgerStore,
    health_path: str | Path | None,
) -> None:
    """Stop-time order: drain and write the final exports, then close server and store.

    ``shutdown`` drains running cycles, writes the ledger snapshot, flushes the
    JSONL export, and writes ``health.json`` with ``status=stopped`` while the
    store is still open. Without ``health_path`` the stopped body lands beside
    the ledger, next to the export files.
    """
    root = store.path.parent
    try:
        await shutdown(
            supervisor,
            store=store,
            health_path=str(health_path if health_path is not None else root / "health.json"),
            journal_dir=str(root / "journal"),
            trades_path=str(root / "trades.jsonl"),
        )
    except Exception as exc:
        log.warning("serve shutdown failed: %s", exc)
    finally:
        with contextlib.suppress(Exception):
            await server.stop()
        with contextlib.suppress(Exception):
            store.close()


async def serve_replay(
    dataset_dir: str | Path,
    filter_cfg: Any,
    *,
    seed: int,
    port: int,
    host: str = "127.0.0.1",
    ledger_path: str | Path | None = None,
    health_path: str | Path | None = None,
    exits: ExitsSettings | None = None,
    budget: RiskBudget | None = None,
    limits: EngineLimits | None = None,
    pace_s: float = SERVE_PACE_S,
    active_set: ParamSet | None = None,
    wake_mode: str = "cadence",
) -> int:
    """D1 serve path: replay a recorded dataset in a loop, serving /healthz and /metrics.

    Binds ``host`` (loopback by default, so direct host runs never expose the
    read-only endpoints to the LAN). The container sets the host to 0.0.0.0
    through explicit configuration (PUMPGROK_HEALTH__HOST via compose) because
    Docker forwards published ports to the container IP, never to its loopback.
    LAN safety for the container comes from the compose file, which publishes
    127.0.0.1:8080 only; there are no unauthenticated write routes.
    SIGINT/SIGTERM stop the loop and the server closes before the store does.
    Fixture time follows the recording (see :func:`serve_fixture_timeline`), paced
    ``pace_s`` real seconds per step; after the last recorded tick the clock keeps
    moving at the tick cadence until stop. A resumed ledger continues its timeline from its last
    recorded stamp, and a promotion a human applied reloads the candidates at the next tick
    boundary.
    Returns 0.
    """
    parts = _build_serve(
        dataset_dir,
        filter_cfg,
        seed=seed,
        ledger_path=ledger_path,
        health_path=health_path,
        exits=exits,
        budget=budget,
        limits=limits,
        active_set=active_set,
        wake_mode=wake_mode,
    )
    supervisor, metrics, store = parts.supervisor, parts.metrics, parts.store
    server = HealthServer(
        WallClock(),  # client read deadlines are real time; the replay clock can stand still
        supervisor.health_status,
        supervisor.ready,
        get_metrics=metrics.exposition,
    )
    try:
        bound = await server.start(host, port)
        log.info("serve listening on %s:%d (ledger_source=replay)", host, bound)
        install_signal_handlers(supervisor.request_stop)
        await serve_fixture_timeline(
            supervisor,
            dataset_stamps(load_dataset(Path(dataset_dir))),
            pace=WallClock(),
            pace_s=pace_s,
            hold=True,
            resume_after=parts.resumed_at,
            rules_reload=parts.rules.reload,
        )
        return 0
    finally:
        await _finish_serve(supervisor, server, store, health_path)
