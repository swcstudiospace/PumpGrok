"""run --record session and live serve paper cycles.

The serve honours the operator's stops: the ``var/desk/KILLSWITCH`` latch and
the halt, kill and strategy-kill rows of the operator ledger. Exit rules, kill
polling and kill flatten run from one clock-scheduled task, so they act on a
silent feed too; curve ticks only wake it early.

The dataset recorder lives at the dataset directory. Portal and logs frames are
recorded before they are pumped, and the clock is pinned to the frame's arrival
ts for the whole pump, so each observation is stamped with that ts rather than
a later processing time. Exactly one config frame records the WatchSet capacity.
getTransaction responses are recorded by the JSON-RPC wrapper during the pump,
at that same ts.
"""

from __future__ import annotations

import asyncio
import logging
import signal
import tempfile
from collections import OrderedDict, deque
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine
from contextlib import AbstractAsyncContextManager, closing
from pathlib import Path
from typing import Any, Literal, cast
from urllib.parse import urlsplit, urlunsplit

from pumpgrok.config.sections.engine import ExitsSettings
from pumpgrok.core.adapter import ExitRuleReason, OrderRequest, Side
from pumpgrok.core.approvals import ApprovalRecord
from pumpgrok.core.errors import OrderRejectedError, OrderUnknownError
from pumpgrok.core.ids import IdFactory, bind_calling_seat
from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.datafeed import transport as feed_transport
from pumpgrok.datafeed.bridge import build_observation_bridge
from pumpgrok.datafeed.logs import PUMP_PROGRAM_ID, LogsFeed
from pumpgrok.datafeed.metadata import MetadataBook
from pumpgrok.datafeed.mintbook import MintBook
from pumpgrok.datafeed.portal import PortalFeed
from pumpgrok.datafeed.price import LivePriceSource
from pumpgrok.datafeed.readonly import ReadOnlyBoundary, ReadTransport
from pumpgrok.datafeed.resync import RollingWindowLimiter
from pumpgrok.datafeed.transport import Arrival, RecordingJsonRpc, read_arrivals
from pumpgrok.datafeed.watchset import WatchSet
from pumpgrok.engine.exits import EXIT_REASONS
from pumpgrok.events.constants import BACKOFF_FACTOR, BACKOFF_INITIAL_S, BACKOFF_MAX_S
from pumpgrok.events.models import Event, EventKind
from pumpgrok.events.sources import SourceSupervisor
from pumpgrok.execution.curve_math import spot_price_scaled
from pumpgrok.execution.paper_adapter.models import CurveSnapshot
from pumpgrok.ledger.autonomy import read_autonomy
from pumpgrok.ledger.paths import DESK_DATA_DIR, PAPER_LEDGER_PATH
from pumpgrok.ledger.stop_state import (
    STOP_ROW_TYPES,
    halt_reason,
    kill_reason,
    killed_strategy_names,
)
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import Clock, format_ts_utc, parse_ts_utc
from pumpgrok.replay.live_recorder import (
    CONFIG_STREAM,
    LOGS_STREAM,
    PORTAL_STREAM,
    LiveRecorder,
)
from pumpgrok.replay.rng import make_rng
from pumpgrok.replay.sources import FixtureCurveSource
from pumpgrok.risk.engine.constants import BUY_SEAT, SELL_SEAT
from pumpgrok.risk.killswitch import ClearRefused, KillSwitch, killswitch_file
from pumpgrok.risk.limits import EngineLimits
from pumpgrok.strategies.base import Intent
from pumpgrok.strategies.tape import Tick
from pumpgrok.supervisor.exit_rules import ExitRules
from pumpgrok.supervisor.live_paper import (
    LivePaperDesk,
    LivePaperRoot,
    build_live_paper,
    build_live_paper_root,
)
from pumpgrok.tools.risk.kill_switch import flatten_hook_for

log = logging.getLogger(__name__)

# The WatchSet capacity a recording admits with. One config frame persists it.
WATCH_CAPACITY = 64

#: The serve desk's strategy set: the repo's canonical default strategy
#: with the backtest runner's canonical breakout threshold.
_SERVE_BREAKOUT_BPS = 100


def _serve_strategy_params(budget: RiskBudget) -> dict[str, dict[str, Any]]:
    """Serve strategy params, with the intent size derived from the budget.

    One serve trade risks the operator's per-trade fraction of the paper
    equity (``max_trade_fraction`` x ``paper_equity_lamports``, both from
    the operator overlay's [risk] block through Settings -- never a
    literal here). The size is passed to the strategy as a construction
    parameter; the risk engine still enforces every limit downstream
    (minimum trade, per-token cap, position limits), so a budget whose
    fraction of equity falls below the minimum trade is refused there,
    not silently rounded up.
    """
    size = int(budget.max_trade_fraction * budget.paper_equity_lamports)
    return {"momentum_breakout": {"breakout_bps": _SERVE_BREAKOUT_BPS, "size_lamports": size}}


_SERVE_CORRELATION_ID = "live-serve"

#: Bounds on the exit reconciler's timer. The upper bound keeps kill polling
#: within one 5 s risk cycle; the lower one stops a zero poll interval spinning.
_RECONCILE_MIN_S = 0.1
_RECONCILE_MAX_S = 5.0


def _operator_autonomy(
    operator_ledger_path: Path,
) -> Literal["manual-ticket", "autonomous-paper"]:
    """Read the operator autonomy level once from the operator ledger.

    The level lives in the operator ledger (``var/ledger.sqlite``), never in
    the serve data dir's own ledger. An absent operator ledger means the
    operator has never set a level: the level is ``manual-ticket`` and the
    read does not create the file.
    """
    if not operator_ledger_path.exists():
        return "manual-ticket"
    with closing(LedgerStore(operator_ledger_path)) as store:
        level = read_autonomy(store)
    return "autonomous-paper" if level == "autonomous-paper" else "manual-ticket"


def _append_serve_note(store: LedgerStore, clock: Clock, key: str, text: str) -> None:
    """Append one serve-path journal note (the intent router's row shape)."""
    ts_utc = format_ts_utc(clock.now())
    store.append(
        ts_utc=ts_utc,
        source="paper",
        correlation_id=_SERVE_CORRELATION_ID,
        idempotency_key=f"{key}|{ts_utc}",
        type="JournalNote",
        payload={
            "source": "paper",
            "seat": "desk",
            "note_kind": "note",
            "text": text,
            "refs": [],
        },
    )


def _journal_serve_refusal(store: LedgerStore, clock: Clock, intent: Intent, reason: str) -> None:
    """Record a serve-path refusal as a journal row, never silently."""
    _append_serve_note(
        store,
        clock,
        f"serve-refusal|{intent.strategy_id}|{intent.mint}|{intent.side}|{intent.size_lamports}",
        (
            f"intent refused {intent.strategy_id} {intent.side} "
            f"{intent.mint} {intent.size_lamports}: {reason}"
        ),
    )


def _operator_buy_stop(operator_ledger_path: Path, clock: Clock, strategy_id: str) -> str | None:
    """Why the operator ledger forbids a buy now, or None when it allows one.

    Read per buy, so a halt or kill recorded while the serve runs applies at
    once. An absent ledger holds no stop; an unreadable one refuses the buy.
    The read never creates the file.
    """
    if not operator_ledger_path.exists():
        return None
    try:
        with closing(LedgerStore(operator_ledger_path)) as store:
            rows = store.read(types=list(STOP_ROW_TYPES), limit=None)
    except Exception as exc:
        return f"operator ledger unreadable: {type(exc).__name__}"
    halted = halt_reason(rows, through_day=format_ts_utc(clock.now())[:10])
    if halted is not None:
        return f"operator halt: {halted}"
    killed = kill_reason(rows)
    if killed is not None:
        return f"operator kill: {killed}"
    if killed_strategy_names(rows, strategy_id):
        return f"operator strategy kill: {strategy_id}"
    return None


def _mirror_operator_clear(
    store: LedgerStore, clock: Clock, operator_ledger_path: Path, latch_path: Path
) -> None:
    """Release the serve ledger's kill once the operator has cleared theirs.

    The serve records a ``KillSwitchSet`` in its own ledger when it observes the
    operator latch, and ``killswitch clear`` writes only the operator ledger.
    The human approval of a clear newer than the serve's set is applied to the
    serve ledger. Nothing happens while the latch file exists or the operator
    ledger still holds a kill, and the latch file is never touched.
    """
    own = store.read(types=["KillSwitchSet", "KillSwitchCleared"], limit=None)
    if not own or own[-1]["type"] != "KillSwitchSet":
        return
    if latch_path.is_file() or not operator_ledger_path.exists():
        return
    with closing(LedgerStore(operator_ledger_path)) as operator:
        kills = operator.read(types=["KillSwitchSet", "KillSwitchCleared"], limit=None)
        if not kills or kills[-1]["type"] != "KillSwitchCleared":
            return
        if parse_ts_utc(str(kills[-1]["ts_utc"])) <= parse_ts_utc(str(own[-1]["ts_utc"])):
            return
        approval_id = kills[-1]["payload"]["approval_id"]
        approvals = [
            row["payload"]
            for row in operator.read(types=["ApprovalRecorded"], limit=None)
            if row["payload"].get("id") == approval_id
        ]
    if not approvals:
        return
    payload = approvals[-1]
    approval = ApprovalRecord(
        id=payload["id"],
        kind=payload["kind"],
        approved_by=payload["approved_by"],
        raw_message=payload["raw_message"],
        at=payload["at"],
    )
    try:
        KillSwitch(clock, store=store).request_clear(
            approval,
            str(payload["raw_message"]),
            ts_utc=format_ts_utc(clock.now()),
            correlation_id=_SERVE_CORRELATION_ID,
        )
    except ClearRefused as exc:
        log.warning("operator kill clear not applied to the serve: %s", exc.detail)


class _LiveCurveSource:
    """The exit rules' curve source over the root's live price source.

    ``curve`` is the price source's own fail-closed read (no fresh live
    observation, no quote). ``last_open_reserves`` remembers the newest
    non-complete snapshot this source returned per mint -- the live
    analogue of the fixture source's last open tick, used to close a
    graduated position at its last pre-graduation reserves.
    """

    def __init__(self, prices: LivePriceSource) -> None:
        self._prices = prices
        self._last_open: OrderedDict[str, tuple[int, int]] = OrderedDict()

    async def curve(self, mint: str) -> CurveSnapshot | None:
        snapshot = await self._prices.curve(mint)
        if snapshot is not None and not snapshot.complete:
            # Bounded like the price source's own maps: the desk watches a
            # bounded set, but churn over a long serve would otherwise grow
            # this per-mint memory with the whole mint universe. Eviction
            # is least-recently-stored, the ReservesCache pattern; a mint
            # whose last open reserves were evicted simply has none, and
            # the exit rules treat that as no quote, never as a price.
            self._last_open[mint] = (snapshot.s_lamports, snapshot.t_units)
            self._last_open.move_to_end(mint)
            while len(self._last_open) > _MAX_OBSERVATIONS:
                self._last_open.popitem(last=False)
        return snapshot

    def last_open_reserves(self, mint: str) -> tuple[int, int] | None:
        return self._last_open.get(mint)


async def _run_exit_cycle(
    desk: LivePaperDesk,
    root: LivePaperRoot,
    exit_box: dict[str, Any],
    ts: float,
) -> None:
    """One serve exit cycle at clock time ``ts``; journaled, never raised.

    Throttled by the exit settings' poll interval: at most one cycle per
    ``stop_loss_poll_seconds``. A cycle refreshes the marks
    through the adapter's combined mark path (the replay cycle's order:
    marks first, so the sell's risk evaluation sees fresh marks and the
    trailing-stop peaks persist), then runs one exit-rules pass, then
    asks the adapter to blind-flatten any position that has had no price
    for the blind window (``blind_max_s``): a mint that went quiet would
    otherwise strand forever -- the exit rules cannot price it and the
    risk engine refuses every new buy while its book is unmarked. Sells
    the rules place land in the ledger through the paper adapter; each
    is journaled here as well, so the serve's own record shows them.
    """
    rules = exit_box.get("rules")
    if rules is None:
        return
    last = exit_box.get("last_check")
    if last is not None and ts - last < exit_box["poll_s"]:
        return
    exit_box["last_check"] = ts
    blind_closed: list[str] = []
    try:
        await root.adapter.mark_open_positions()
        sells = await rules.check(ts)
        for position in await root.adapter.positions():
            row = await root.adapter.check_blind(
                position.mint, correlation_id=_SERVE_CORRELATION_ID
            )
            if row is not None:
                blind_closed.append(position.mint)
    except Exception as exc:  # a failed cycle is recorded, never raised
        _append_serve_note(
            desk.store,
            desk.clock,
            f"serve-exit|{ts}",
            f"exit cycle failed: {exc}",
        )
        return
    for mint in blind_closed:
        _append_serve_note(
            desk.store,
            desk.clock,
            f"serve-exit|{mint}|blind_flatten|{ts}",
            f"exit blind_flatten {mint}: closed at last good after the blind window",
        )
    for sell in sells:
        _append_serve_note(
            desk.store,
            desk.clock,
            f"serve-exit|{sell.mint}|{sell.rule}|{ts}",
            f"exit {sell.rule} {sell.mint}: {sell.status} {sell.reason}".rstrip(),
        )


async def _reconcile_exits(
    *,
    desk: LivePaperDesk,
    root: LivePaperRoot,
    exit_box: dict[str, Any],
    clock: Clock,
    nudge: asyncio.Event,
    stop: asyncio.Event,
    operator_ledger_path: Path,
    latch_path: Path,
) -> None:
    """Run kill handling and the exit cycle on the clock until ``stop`` is set.

    This one task is the only driver of exits and kill flatten, so passes never
    overlap. It wakes on its timer or on ``nudge`` (a curve tick), whichever
    comes first, and makes one last pass after ``stop``. A failed step is logged
    and tried again on the next pass; it never skips the other steps.
    """
    interval = min(max(exit_box["poll_s"], _RECONCILE_MIN_S), _RECONCILE_MAX_S)
    while True:
        nudge.clear()
        try:
            _mirror_operator_clear(desk.store, clock, operator_ledger_path, latch_path)
        except Exception as exc:
            log.warning("serve kill-clear check failed (%s)", type(exc).__name__)
        try:
            await root.risk.poll_kill_sources()
        except Exception as exc:
            log.warning("serve kill poll failed (%s): %s", type(exc).__name__, exc)
        try:
            await _run_exit_cycle(desk, root, exit_box, clock.now())
        except Exception as exc:
            log.warning("serve exit pass failed (%s): %s", type(exc).__name__, exc)
        if stop.is_set():
            return
        await _wait_for_arrival(nudge, clock, interval)


def _step_in_order(desk: LivePaperDesk, order: dict[str, Any], tick: Tick) -> list[Intent] | None:
    """Step one tick, or drop it (counted and journaled) if it is out of order.

    Returns the runtime's intents, or None when the tick's ts is older than
    the last stepped ts. The caller holds the drive lock, so the check and
    the step are atomic against concurrent deliveries.
    """
    last_ts = order["last_tick_ts"]
    if last_ts is not None and tick.ts < last_ts:
        order["dropped_out_of_order"] += 1
        _append_serve_note(
            desk.store,
            desk.clock,
            f"serve-drive-drop|{tick.mint}|{tick.ts}",
            (
                f"out-of-order tick dropped for {tick.mint}: ts {tick.ts} "
                f"is before last stepped ts {last_ts}; "
                f"dropped total {order['dropped_out_of_order']}"
            ),
        )
        return None
    intents: list[Intent] = desk.runtime.step(tick)
    order["last_tick_ts"] = tick.ts
    return intents


def _make_trader_handler(
    desk_box: dict[str, LivePaperDesk],
    root_box: dict[str, LivePaperRoot],
    order_box: dict[str, Any] | None = None,
    *,
    nudge: asyncio.Event | None = None,
    buy_stop: Callable[[Intent], str | None] | None = None,
) -> Callable[[Event], Awaitable[None]]:
    """Build the serve's bus handler: curve ticks drive the trading desk.

    The root is built with this handler before the desk exists (the desk is
    composed over the root), so both are late-bound through their boxes and
    a delivery before composition lands is a no-op. The handler never
    raises: a failed drive or a failed placement is journaled instead of
    failing the bus delivery. ``buy_stop`` names why a buy intent is
    forbidden, and such an intent is journaled and not routed. Every curve
    tick, whatever its outcome, sets ``nudge`` to wake the exit reconciler.

    Tick ordering (SPE-41347 follow-up): the runtime requires globally
    non-decreasing tick timestamps, but the bus delivers curve ticks on
    per-mint P2 lanes, so deliveries for different mints race and a tick
    stamped earlier than the last stepped tick can arrive after it (the
    fix-package live proof journaled exactly one such "strategy drive
    failed: runtime ticks must be in non-decreasing ts order"). The guard
    lives here, at the handler boundary: deliveries are serialised on one
    lock, a tick older than the last stepped ts is dropped -- never
    silently: it is counted in ``order_box`` (``last_tick_ts`` /
    ``dropped_out_of_order``) and journaled -- and the runtime's own
    non-decreasing invariant is not relaxed.
    """
    order: dict[str, Any] = order_box if order_box is not None else {}
    order.setdefault("last_tick_ts", None)
    order.setdefault("dropped_out_of_order", 0)
    drive_lock = asyncio.Lock()

    async def _trade_on_tick(event: Event) -> None:
        """Drive the strategy runtime from one bus event; never raise.

        Only curve ticks carry prices. A tick becomes a strategy Tick priced
        by the canonical conversion (:func:`spot_price_scaled`, the same one
        the backtest runner uses); the runtime's intents are routed, and a
        placement failure is journaled as a refusal in the router's own
        shape instead of failing the bus delivery.
        """
        if event.kind is not EventKind.curve_tick:
            return
        try:
            await _drive(event)
        finally:
            if nudge is not None:
                nudge.set()

    async def _drive(event: Event) -> None:
        desk = desk_box.get("desk")
        if desk is None:
            return
        payload = event.payload
        mint = str(payload["mint"])
        root = root_box.get("root")
        try:
            units = int(payload["T"])
            if units <= 0:
                return
            tick = Tick(
                ts=parse_ts_utc(str(payload["ts_utc"])),
                mint=mint,
                price_lamports=spot_price_scaled(int(payload["S"]), units),
            )
            # Read the curve through the root's price source, as a seat's
            # price read would: the read returns the current snapshot and,
            # through the source's observer, warms the reserves cache the
            # risk engine's liquidity floor consults. Without a read the
            # cache stays cold and every buy fails that floor closed.
            if root is not None:
                await root.prices.curve(mint)
            async with drive_lock:
                intents = _step_in_order(desk, order, tick)
                if intents is None:
                    return
        except Exception as exc:  # a failed drive is recorded, never raised
            _append_serve_note(
                desk.store,
                desk.clock,
                f"serve-drive|{mint}",
                f"strategy drive failed for {mint}: {exc}",
            )
            return
        await _route_intents(desk, intents, buy_stop)

    return _trade_on_tick


async def _route_intents(
    desk: LivePaperDesk,
    intents: list[Intent],
    buy_stop: Callable[[Intent], str | None] | None = None,
) -> None:
    """Route each intent through the desk's router as the buy seat; never raise."""
    for intent in intents:
        try:
            if buy_stop is not None and intent.side == "buy":
                stopped = buy_stop(intent)
                if stopped is not None:
                    _journal_serve_refusal(desk.store, desk.clock, intent, stopped)
                    continue
            # Placement is the sniper seat's paper write: the adapter's
            # risk evaluation reads the calling seat, and buys may only
            # come from BUY_SEAT, so bind it for the route, exactly as
            # the seat runtime binds it around the exec.place tool.
            with bind_calling_seat(BUY_SEAT):
                await desk.router.route(intent)
        except Exception as exc:  # a failed placement is a recorded refusal
            _journal_serve_refusal(desk.store, desk.clock, intent, f"place failed: {exc}")


_POLL_S = 0.05
_RATE_LIMIT = 10_000
_RATE_WINDOW_S = 10.0
_MAX_AGE_S = 10.0
# Fresh-mint observation capacity for one serve/record window. The desk
# watches at most WATCH_CAPACITY (64) mints, so 256 residents cover the
# whole watch set with 4x headroom for burst churn inside a 10 s window,
# while staying a hard memory bound (each resident is one small frame).
# At the bound the price source evicts the stalest mint instead of
# raising, so no burst can kill the serve through this map.
_MAX_OBSERVATIONS = 256
_INBOX_DEPTH = 16


class PinnedClock:
    """A clock whose ``now`` stays at the frame arrival ts until ``release``."""

    def __init__(self, inner: Clock) -> None:
        self._inner = inner
        self._pinned: float | None = None

    def pin(self, ts: float) -> None:
        self._pinned = ts

    def release(self) -> None:
        self._pinned = None

    def now(self) -> float:
        if self._pinned is not None:
            return self._pinned
        return self._inner.now()

    def monotonic(self) -> float:
        return self._inner.monotonic()

    def utc_iso(self) -> str:
        return format_ts_utc(self.now())

    async def sleep(self, seconds: float) -> None:
        await self._inner.sleep(seconds)

    def timeout(self, seconds: float) -> AbstractAsyncContextManager[None]:
        return self._inner.timeout(seconds)


def recorder_factory(dataset_dir: Path, *, clock: Clock) -> LiveRecorder:
    """Default dataset recorder. Tests replace this to log call order."""
    return LiveRecorder(dataset_dir, clock=clock)


def _ws_url(endpoint: str) -> str:
    """The websocket form of an https RPC endpoint. Query and userinfo are dropped."""
    parts = urlsplit(endpoint)
    scheme = "wss" if parts.scheme == "https" else parts.scheme
    return urlunsplit((scheme, parts.netloc, parts.path, "", ""))


def _portal_allowed(payload: dict[str, object], mints: frozenset[str] | None) -> bool:
    """True when the portal frame may be admitted. A filter drops every other mint."""
    if mints is None:
        return True
    mint = payload.get("mint")
    return isinstance(mint, str) and mint in mints


class _PushFrames:
    """One frame is pushed, then pump_once reads it. An empty pull is a programming error."""

    def __init__(self) -> None:
        self._pending: deque[object] = deque()

    def push(self, frame: object) -> None:
        self._pending.append(frame)

    async def next_frame(self) -> object:
        if not self._pending:
            raise AssertionError("pump_once with no pushed frame")
        return self._pending.popleft()

    async def reconnect(self) -> None:
        return None


async def _no_event_consumers(_event: Event) -> None:
    """Curve ticks reach the dataset through the recorder, not an event consumer."""


def _refuse_dead_letter(event: Event) -> None:
    raise RuntimeError(f"record session has no dead-letter sink for {event.kind}")


def _take_next(inboxes: dict[str, asyncio.Queue[Arrival]], last: str) -> Arrival | None:
    """The next queued arrival. The socket after ``last`` goes first, so a burst on one socket
    yields to the other on every turn."""
    other = LOGS_STREAM if last == PORTAL_STREAM else PORTAL_STREAM
    for stream in (other, last):
        inbox = inboxes[stream]
        if not inbox.empty():
            return inbox.get_nowait()
    return None


async def _wait_for_arrival(wake: asyncio.Event, clock: Clock, seconds: float) -> None:
    """Wait until ``wake`` is set, or ``seconds`` pass on ``clock``."""
    try:
        async with clock.timeout(seconds):
            await wake.wait()
    except TimeoutError:
        return


async def _aclose(agen: AsyncIterator[object]) -> None:
    """Close an async generator. aiter() is typed as AsyncIterator, which has no aclose."""
    close = getattr(agen, "aclose", None)
    if close is None:
        return
    await close()


async def _apply(
    feed: PortalFeed | LogsFeed,
    frames: _PushFrames,
    payload: dict[str, object],
) -> None:
    frames.push(payload)
    await feed.pump_once()


async def _pump(
    *,
    clock: PinnedClock,
    arrivals: Clock,
    deadline: float,
    portal: PortalFeed,
    logs: LogsFeed,
    recorder: LiveRecorder,
    portal_frames: _PushFrames,
    logs_frames: _PushFrames,
    portal_socket: AsyncIterator[object],
    logs_socket: AsyncIterator[object],
    mints: frozenset[str] | None,
) -> None:
    """Feed each arrival to its feed, alternating between sockets, until the deadline or both end.

    Each socket is drained by its own reader task into its own bounded inbox. When both have
    arrivals queued, the turn passes to the other socket, so a burst on one cannot run ahead
    of the other. A quiet poll never cancels a socket. A frame is recorded and pumped while the
    clock is pinned to its arrival ts, and the pin releases before the next arrival is taken.
    """
    wake = asyncio.Event()
    inboxes: dict[str, asyncio.Queue[Arrival]] = {
        PORTAL_STREAM: asyncio.Queue(maxsize=_INBOX_DEPTH),
        LOGS_STREAM: asyncio.Queue(maxsize=_INBOX_DEPTH),
    }
    readers = [
        asyncio.create_task(
            read_arrivals(
                portal_socket,
                stream=PORTAL_STREAM,
                now=arrivals.now,
                inbox=inboxes[PORTAL_STREAM],
                wake=wake,
            )
        ),
        asyncio.create_task(
            read_arrivals(
                logs_socket,
                stream=LOGS_STREAM,
                now=arrivals.now,
                inbox=inboxes[LOGS_STREAM],
                wake=wake,
            )
        ),
    ]
    open_streams = {PORTAL_STREAM, LOGS_STREAM}
    last = LOGS_STREAM
    try:
        while open_streams:
            remaining = deadline - clock.monotonic()
            if remaining <= 0:
                break
            arrival = _take_next(inboxes, last)
            if arrival is None:
                await _wait_for_arrival(wake, clock, min(_POLL_S, remaining))
                wake.clear()
                continue
            last = arrival.stream
            payload = arrival.payload
            if payload is None:
                if arrival.failure is not None:
                    raise arrival.failure
                open_streams.discard(arrival.stream)
                continue
            clock.pin(arrival.ts)
            try:
                recorder.record_frame({"stream": arrival.stream, "payload": payload})
                if arrival.stream != PORTAL_STREAM:
                    await _apply(logs, logs_frames, payload)
                elif _portal_allowed(payload, mints):
                    await _apply(portal, portal_frames, payload)
            finally:
                clock.release()
    finally:
        for reader in readers:
            reader.cancel()
        await asyncio.gather(*readers, return_exceptions=True)
        await _aclose(portal_socket)
        await _aclose(logs_socket)


async def _record_session(
    dataset_dir: Path,
    *,
    duration_s: float,
    mints: frozenset[str] | None,
    clock: Clock,
    transport: ReadTransport,
    recorder_factory: Callable[..., LiveRecorder],
    endpoint: str,
    budget: RiskBudget,
    limits: EngineLimits,
    rng_seed: int,
    max_age_s: float,
    max_observations: int,
    portal_ws_url: str,
    session_factory: Callable[[str], feed_transport.WebsocketSession] | None = None,
) -> Path:
    pinned = PinnedClock(clock)
    recorder = recorder_factory(dataset_dir, clock=pinned)
    recorder.record_frame({"stream": CONFIG_STREAM, "payload": {"watch_capacity": WATCH_CAPACITY}})
    # PumpPortal and the RPC logs websocket send nothing until a subscription
    # frame is written to the socket, so the sockets are persistent sessions
    # behind the routed transport (as in _serve): subscriptions go over the
    # websockets, plain RPC reads over HTTP. Bare read-only sockets that never
    # subscribed left every live recording silent and unsealable.
    factory = (
        session_factory
        if session_factory is not None
        else lambda url: feed_transport.WebsocketSession(url, clock=clock)
    )
    routed = feed_transport.RoutedReadTransport(
        http=transport,
        portal=factory(portal_ws_url),
        logs=factory(_ws_url(endpoint)),
    )
    rpc = RecordingJsonRpc(endpoint, routed, recorder, pinned)
    try:
        await _record_subscribed(
            dataset_dir,
            pinned=pinned,
            arrivals=clock,
            duration_s=duration_s,
            mints=mints,
            recorder=recorder,
            rpc=rpc,
            routed=routed,
            endpoint=endpoint,
            budget=budget,
            limits=limits,
            rng_seed=rng_seed,
            max_age_s=max_age_s,
            max_observations=max_observations,
        )
    finally:
        await routed.aclose()
    return dataset_dir


async def _record_subscribed(
    dataset_dir: Path,
    *,
    pinned: PinnedClock,
    arrivals: Clock,
    duration_s: float,
    mints: frozenset[str] | None,
    recorder: LiveRecorder,
    rpc: RecordingJsonRpc,
    routed: feed_transport.RoutedReadTransport,
    endpoint: str,
    budget: RiskBudget,
    limits: EngineLimits,
    rng_seed: int,
    max_age_s: float,
    max_observations: int,
) -> None:
    """Subscribe both feeds on their sockets, pump arrivals for ``duration_s``, then seal.

    The window starts once both feeds are subscribed, so setup time does not shorten
    the recording. ``duration_s`` also bounds the subscription retries.
    """
    with tempfile.TemporaryDirectory() as scratch:
        scratch_path = Path(scratch)
        root = await build_live_paper_root(
            mode="paper",
            endpoint=endpoint,
            transport=rpc,
            clock=pinned,
            rng_seed=rng_seed,
            data_dir=scratch_path,
            budget=budget,
            limits=limits,
            max_age_s=max_age_s,
            max_observations=max_observations,
        )
        try:
            boundary = ReadOnlyBoundary(endpoint=endpoint, transport=rpc)
            limiter = RollingWindowLimiter(pinned, limit=_RATE_LIMIT, window_s=_RATE_WINDOW_S)
            watch = WatchSet(max_watched_mints=WATCH_CAPACITY)
            mintbook = MintBook(watch=watch)
            bridge = build_observation_bridge(
                clock=pinned,
                handler=_no_event_consumers,
                dlq=_refuse_dead_letter,
                recorder=recorder,
                price=root.prices,
            )
            portal_frames, logs_frames = _PushFrames(), _PushFrames()
            # One supervisor per feed, as in _serve: the pump pins the shared
            # clock to each arrival in turn and arrivals interleave across the
            # two sockets, so a supervisor shared by both feeds would see the
            # other feed's earlier arrivals as non-monotonic frame timestamps.
            with (
                closing(
                    SourceSupervisor(
                        pinned, make_rng(rng_seed), path=scratch_path / "portal-feed-cursor.sqlite"
                    )
                ) as portal_supervisor,
                closing(
                    SourceSupervisor(
                        pinned, make_rng(rng_seed), path=scratch_path / "logs-feed-cursor.sqlite"
                    )
                ) as logs_supervisor,
            ):
                # One metadata book per session, shared by both feeds: the
                # portal feed deposits creation evidence, the logs feed
                # deposits buyer evidence and stamps it onto recorded ticks.
                metadata = MetadataBook()
                portal = PortalFeed(
                    boundary=boundary,
                    frames=portal_frames,
                    clock=pinned,
                    supervisor=portal_supervisor,
                    mintbook=mintbook,
                    bridge=bridge,
                    limiter=limiter,
                    metadata=metadata,
                )
                logs = LogsFeed(
                    boundary=boundary,
                    frames=logs_frames,
                    clock=pinned,
                    supervisor=logs_supervisor,
                    watch=watch,
                    bridge=bridge,
                    limiter=limiter,
                    metadata=metadata,
                )
                await _subscribe_with_retry(
                    portal, logs, clock=pinned, deadline=pinned.monotonic() + duration_s
                )
                await _pump(
                    clock=pinned,
                    arrivals=arrivals,
                    deadline=pinned.monotonic() + duration_s,
                    portal=portal,
                    logs=logs,
                    recorder=recorder,
                    portal_frames=portal_frames,
                    logs_frames=logs_frames,
                    portal_socket=routed.portal_frames(),
                    logs_socket=routed.logs_frames(),
                    mints=mints,
                )
            recorder.seal(portal.gaps, logs.gaps)
        finally:
            root.close()


def record_session(
    dataset_dir: Path,
    *,
    duration_s: float,
    mints: frozenset[str] | None,
    clock: Clock,
    transport: ReadTransport,
    recorder_factory: Callable[..., LiveRecorder],
    endpoint: str,
    budget: RiskBudget,
    limits: EngineLimits,
    rng_seed: int = 0,
    max_age_s: float = _MAX_AGE_S,
    max_observations: int = _MAX_OBSERVATIONS,
    portal_ws_url: str | None = None,
    session_factory: Callable[[str], feed_transport.WebsocketSession] | None = None,
) -> Path:
    """Record a paper session into ``dataset_dir`` and seal it.

    Subscribes on the portal and logs websockets, then runs for ``duration_s``
    on ``clock``, or until both frame sources end. Returns the sealed directory.
    ``session_factory`` builds the websocket session for a URL; tests pass a
    scripted one, and the default opens a real read-only socket.
    """
    if isinstance(duration_s, bool) or not isinstance(duration_s, (int, float)) or duration_s <= 0:
        raise ValueError("duration_s must be positive")
    portal_url = portal_ws_url if portal_ws_url is not None else _ws_url(endpoint)
    return asyncio.run(
        _record_session(
            dataset_dir,
            duration_s=float(duration_s),
            mints=mints,
            clock=clock,
            transport=transport,
            recorder_factory=recorder_factory,
            endpoint=endpoint,
            budget=budget,
            limits=limits,
            rng_seed=rng_seed,
            max_age_s=max_age_s,
            max_observations=max_observations,
            portal_ws_url=portal_url,
            session_factory=session_factory,
        )
    )


async def _paper_cycle(root: object) -> None:
    """One paper cycle: the two portal subscriptions and one logs subscription."""
    boundary = root.boundary  # type: ignore[attr-defined]
    await boundary.portal("subscribeNewToken")
    await boundary.portal("subscribeMigration")
    await boundary.rpc(
        "logsSubscribe",
        [{"mentions": [PUMP_PROGRAM_ID]}, {"commitment": "confirmed"}],
    )


async def _until_stopped(root: object, clock: Clock) -> None:
    """Subscribe once, then wait until SIGTERM or SIGINT.

    The subscriptions are sent once. The wait only checks for a stop signal, so repeated
    cycles never stack server-side subscriptions.
    """
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    installed: list[signal.Signals] = []
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except (NotImplementedError, RuntimeError, ValueError):
            continue
        installed.append(sig)
    try:
        await _paper_cycle(root)
        while not stop.is_set():
            await clock.sleep(1.0)
    finally:
        for sig in installed:
            loop.remove_signal_handler(sig)


# How long one ``--once`` serve cycle pumps live frames after subscribing.
_ONCE_PUMP_WINDOW_S = 30.0


async def _pump_until_stopped(pump: Coroutine[Any, Any, None]) -> None:
    """Run the serve pump until SIGTERM or SIGINT, or until the pump itself ends."""
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    installed: list[signal.Signals] = []
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except (NotImplementedError, RuntimeError, ValueError):
            continue
        installed.append(sig)
    pump_task = asyncio.create_task(pump)
    stop_task = asyncio.create_task(stop.wait())
    try:
        await asyncio.wait({pump_task, stop_task}, return_when=asyncio.FIRST_COMPLETED)
        if pump_task.done() and not pump_task.cancelled():
            failure = pump_task.exception()
            if failure is not None:
                raise failure
    finally:
        pump_task.cancel()
        stop_task.cancel()
        await asyncio.gather(pump_task, stop_task, return_exceptions=True)
        for sig in installed:
            loop.remove_signal_handler(sig)


async def _subscribe_with_retry(
    portal: PortalFeed,
    logs: LogsFeed,
    *,
    clock: PinnedClock,
    deadline: float | None,
) -> None:
    """Subscribe both feeds, retrying transport failures with backoff.

    A provider outage at startup must not kill the serve: from 2026-12-04
    11:55 UTC PumpPortal's websocket backend answered HTTP 502 and every
    serve start died at ``portal.subscribe()``, looping under systemd
    while the provider was down. The serve instead stays up and retries
    on the shared backoff shape (BACKOFF_INITIAL_S x BACKOFF_FACTOR,
    capped at BACKOFF_MAX_S) until the provider returns. ``deadline``
    bounds the retries for a bounded (``--once``) serve; a continuous
    serve passes None and retries until success or shutdown. Boundary
    refusals that are configuration errors (ValueError) are never
    retried, and cancellation always propagates.
    """
    delay = BACKOFF_INITIAL_S
    while True:
        try:
            await portal.subscribe()
            await logs.subscribe()
            return
        except asyncio.CancelledError:
            raise
        except ValueError:
            raise
        except Exception:
            if deadline is not None and clock.monotonic() >= deadline:
                raise
            log.warning("serve subscription failed; retrying in %.1fs", delay)
            await clock.sleep(delay)
            delay = min(delay * BACKOFF_FACTOR, BACKOFF_MAX_S)


def _serve_exit_rules(
    root: LivePaperRoot,
    *,
    clock: Clock,
    limits: EngineLimits,
    exits: ExitsSettings,
) -> ExitRules:
    """The serve's exit rules, selling and graduating through the root's paper adapter."""
    # The exit seat's writes, composed over the root's adapter: a rule
    # sell is one paper order carrying the position's ticket and full
    # token units, placed as SELL_SEAT exactly as buys are placed as
    # BUY_SEAT. A risk refusal is a clean "rejected" outcome for the
    # rules (the adapter already recorded it); an unknown outcome is
    # reported as such so the rules hold the position out, never
    # retrying a sell whose fate is unclear (R18, single-send).
    exit_ids = IdFactory(clock, make_rng())

    async def _place_serve_sell(mint: str, ticket: str, units: int, rule: str) -> dict[str, Any]:
        request = OrderRequest(
            ticket_id=ticket,
            mint=mint,
            side=Side.SELL,
            decision_id=exit_ids.ulid(),
            token_units=units,
            max_slippage_bps=limits.max_slippage_bps,
            approval_id=f"apr-{exit_ids.ulid()}",
            exit_reason=cast(ExitRuleReason, rule) if rule in EXIT_REASONS else None,
            correlation_id=_SERVE_CORRELATION_ID,
        )
        try:
            with bind_calling_seat(SELL_SEAT):
                fill = await root.adapter.place(request)
        except OrderRejectedError as exc:
            return {"status": "rejected", "reason": str(exc)}
        except OrderUnknownError as exc:
            return {"status": "unknown", "reason": str(exc)}
        return {"status": str(fill.status), "reason": fill.reason or ""}

    async def _close_serve_graduated(mint: str, last_s: int, last_t: int) -> dict[str, Any] | None:
        with bind_calling_seat(SELL_SEAT):
            return await root.adapter.close_on_graduation(
                mint, last_s=last_s, last_t=last_t, source="paper"
            )

    return ExitRules(
        store=root.store,
        # ExitRules annotates the concrete fixture source; it relies
        # only on the async curve read and last_open_reserves, which
        # the live source provides over the price source.
        curves=cast(FixtureCurveSource, _LiveCurveSource(root.prices)),
        exits=exits,
        clock=clock,
        place_sell=_place_serve_sell,
        graduate=_close_serve_graduated,
    )


async def _pump_serve_feeds(
    root: LivePaperRoot,
    routed: feed_transport.RoutedReadTransport,
    *,
    clock: Clock,
    data_dir: Path,
    rng_seed: int,
    once: bool,
    pump_window_s: float | None,
) -> None:
    """Subscribe both feeds and pump them into the root's bridge.

    ``once`` pumps one window (``pump_window_s``, ``_ONCE_PUMP_WINDOW_S`` when None);
    otherwise the pump runs until SIGTERM or SIGINT, or until both sockets end.
    """
    pinned = PinnedClock(clock)
    watch = WatchSet(max_watched_mints=WATCH_CAPACITY)
    mintbook = MintBook(watch=watch)
    # One metadata book for the serve, shared by both feeds: the portal
    # feed deposits creation evidence, the logs feed deposits buyer
    # evidence and stamps it onto the ticks the recorder writes.
    metadata = MetadataBook()
    limiter = RollingWindowLimiter(pinned, limit=_RATE_LIMIT, window_s=_RATE_WINDOW_S)
    portal_frames, logs_frames = _PushFrames(), _PushFrames()
    # One supervisor per feed: the pump pins the shared clock to each
    # arrival in turn, and arrivals interleave across the two sockets, so
    # a supervisor shared by both feeds would see the other feed's earlier
    # arrivals as non-monotonic frame timestamps.
    with (
        closing(
            SourceSupervisor(
                pinned, make_rng(rng_seed), path=data_dir / "portal-feed-cursor.sqlite"
            )
        ) as portal_supervisor,
        closing(
            SourceSupervisor(pinned, make_rng(rng_seed), path=data_dir / "logs-feed-cursor.sqlite")
        ) as logs_supervisor,
    ):
        portal = PortalFeed(
            boundary=root.boundary,
            frames=portal_frames,
            clock=pinned,
            supervisor=portal_supervisor,
            mintbook=mintbook,
            bridge=root.bridge,
            limiter=limiter,
            metadata=metadata,
        )
        logs = LogsFeed(
            boundary=root.boundary,
            frames=logs_frames,
            clock=pinned,
            supervisor=logs_supervisor,
            watch=watch,
            bridge=root.bridge,
            limiter=limiter,
            metadata=metadata,
        )
        window = _ONCE_PUMP_WINDOW_S if pump_window_s is None else pump_window_s
        await _subscribe_with_retry(
            portal,
            logs,
            clock=pinned,
            deadline=pinned.monotonic() + window if once else None,
        )
        if once:
            await _pump(
                clock=pinned,
                arrivals=clock,
                deadline=pinned.monotonic() + window,
                portal=portal,
                logs=logs,
                recorder=root.bridge.recorder,
                portal_frames=portal_frames,
                logs_frames=logs_frames,
                portal_socket=routed.portal_frames(),
                logs_socket=routed.logs_frames(),
                mints=None,
            )
        else:
            await _pump_until_stopped(
                _pump(
                    clock=pinned,
                    arrivals=clock,
                    deadline=float("inf"),
                    portal=portal,
                    logs=logs,
                    recorder=root.bridge.recorder,
                    portal_frames=portal_frames,
                    logs_frames=logs_frames,
                    portal_socket=routed.portal_frames(),
                    logs_socket=routed.logs_frames(),
                    mints=None,
                )
            )


async def _serve(
    *,
    endpoint: str,
    transport: ReadTransport,
    clock: Clock,
    data_dir: Path,
    budget: RiskBudget,
    limits: EngineLimits,
    once: bool,
    rng_seed: int,
    max_age_s: float,
    max_observations: int,
    portal_ws_url: str | None = None,
    pump_window_s: float | None = None,
    session_factory: Callable[[str], feed_transport.WebsocketSession] | None = None,
    operator_ledger_path: Path = PAPER_LEDGER_PATH,
    exits: ExitsSettings | None = None,
    killswitch_path: Path | None = None,
) -> None:
    """Serve the live-data paper desk: subscribe on the sockets, then pump them.

    The subscriptions are websocket-only methods, so the boundary's transport is
    the routed one: portal subscriptions go over the PumpPortal socket, the logs
    subscription over the RPC websocket, and plain RPC reads over HTTP. Frames
    arriving on the two sockets are pumped through the same PortalFeed/LogsFeed
    pair the recorder composes, into the live paper root's bridge.

    The serve also trades on paper (OD-04, human:Ove 2026-12-01): the bridge's
    bus carries each curve tick to the trader handler, which steps the strategy
    runtime and routes its intents through the intent router into the root's
    paper adapter. The autonomy level is read once, here, from the operator
    ledger and passed to both the router and the root's risk engine; below
    ``autonomous-paper`` every intent is refused and journaled, and no order is
    placed. A clock-scheduled reconciler runs the exit cycle: marks through the
    adapter and one exit-rules pass under the operator's exit settings
    (``exits``, the Settings [exits] block; defaults when not passed), with rule
    sells placed through the root's paper adapter as the exit seat -- the replay
    cycle's machinery, composed over live curves instead of fixture curves.

    ``killswitch_path`` is the operator kill latch, ``var/desk/KILLSWITCH`` when
    not passed. It blocks orders and, on a flatten request, closes every open
    position. Halt and kill rows in the operator ledger refuse buys.
    """
    latch_path = killswitch_path if killswitch_path is not None else killswitch_file(DESK_DATA_DIR)
    portal_url = portal_ws_url if portal_ws_url is not None else _ws_url(endpoint)
    factory = (
        session_factory
        if session_factory is not None
        else lambda url: feed_transport.WebsocketSession(url, clock=clock)
    )
    routed = feed_transport.RoutedReadTransport(
        http=transport,
        portal=factory(portal_url),
        logs=factory(_ws_url(endpoint)),
    )
    rpc = RecordingJsonRpc(endpoint, routed, None, clock)
    autonomy = _operator_autonomy(operator_ledger_path)
    exit_settings = exits if exits is not None else ExitsSettings()
    desk_box: dict[str, LivePaperDesk] = {}
    root_box: dict[str, LivePaperRoot] = {}
    exit_box: dict[str, Any] = {"poll_s": exit_settings.stop_loss_poll_seconds}
    # Tick-ordering guard state for the trader handler: last stepped ts and
    # the out-of-order drop counter (journal notes carry the same facts).
    order_box: dict[str, Any] = {"last_tick_ts": None, "dropped_out_of_order": 0}
    nudge, stop_exits = asyncio.Event(), asyncio.Event()
    reconciler: asyncio.Task[None] | None = None

    def _buy_stop(intent: Intent) -> str | None:
        return _operator_buy_stop(operator_ledger_path, clock, intent.strategy_id)

    root = await build_live_paper_root(
        mode="paper",
        endpoint=endpoint,
        transport=rpc,
        clock=clock,
        rng_seed=rng_seed,
        data_dir=data_dir,
        budget=budget,
        limits=limits,
        max_age_s=max_age_s,
        max_observations=max_observations,
        handler=_make_trader_handler(
            desk_box, root_box, order_box, nudge=nudge, buy_stop=_buy_stop
        ),
        autonomy=autonomy,
        killswitch_path=latch_path,
    )
    root_box["root"] = root
    try:
        root.risk.attach_flatten_hook(
            flatten_hook_for(root.store, root.adapter.inflight_barrier, root.adapter.close_position)
        )
        # The trading desk over the root's store and adapter. Its runtime and
        # router are the trading path; order placement reads prices through
        # the root's own price source inside the root's adapter. The desk's
        # own price source shares the root's health supervisor and is not on
        # the placement path.
        desk_box["desk"] = build_live_paper(
            mode="paper",
            store=root.store,
            clock=clock,
            place=root.adapter.place,
            desk_budget_lamports=budget.paper_equity_lamports,
            params=_serve_strategy_params(budget),
            autonomy=autonomy,
            price_health=root.health,
        )

        exit_box["rules"] = _serve_exit_rules(root, clock=clock, limits=limits, exits=exit_settings)
        await root.bridge.bus.start()
        reconciler = asyncio.create_task(
            _reconcile_exits(
                desk=desk_box["desk"],
                root=root,
                exit_box=exit_box,
                clock=clock,
                nudge=nudge,
                stop=stop_exits,
                operator_ledger_path=operator_ledger_path,
                latch_path=latch_path,
            )
        )
        await _pump_serve_feeds(
            root,
            routed,
            clock=clock,
            data_dir=data_dir,
            rng_seed=rng_seed,
            once=once,
            pump_window_s=pump_window_s,
        )
    finally:
        try:
            await root.bridge.bus.shutdown()
        finally:
            if reconciler is not None:
                stop_exits.set()
                nudge.set()
                await reconciler
            root.close()
            await routed.aclose()


def serve_once(
    *,
    endpoint: str,
    transport: ReadTransport,
    clock: Clock,
    data_dir: Path,
    budget: RiskBudget,
    limits: EngineLimits,
    once: bool = True,
    rng_seed: int = 0,
    max_age_s: float = _MAX_AGE_S,
    max_observations: int = _MAX_OBSERVATIONS,
    portal_ws_url: str | None = None,
    pump_window_s: float | None = None,
    session_factory: Callable[[str], feed_transport.WebsocketSession] | None = None,
    operator_ledger_path: Path = PAPER_LEDGER_PATH,
    exits: ExitsSettings | None = None,
    killswitch_path: Path | None = None,
) -> int:
    """Build the live-data paper root, subscribe on the sockets and pump live frames.

    ``once`` subscribes and pumps for one bounded window (``pump_window_s``,
    default :data:`_ONCE_PUMP_WINDOW_S`). Without it, the pump runs until
    SIGTERM or SIGINT. Returns 0.

    ``operator_ledger_path`` is where the operator autonomy level is read
    from (once, at startup) and where halt and kill rows are read before each
    buy; it defaults to the canonical paper ledger path and is never written
    by the serve. ``killswitch_path`` is the operator kill latch
    (``var/desk/KILLSWITCH`` when not passed). ``exits`` carries the operator's
    exit settings (the Settings [exits] block); the model defaults apply
    when it is not passed.
    """
    asyncio.run(
        _serve(
            endpoint=endpoint,
            transport=transport,
            clock=clock,
            data_dir=data_dir,
            budget=budget,
            limits=limits,
            once=once,
            rng_seed=rng_seed,
            max_age_s=max_age_s,
            max_observations=max_observations,
            portal_ws_url=portal_ws_url,
            pump_window_s=pump_window_s,
            session_factory=session_factory,
            operator_ledger_path=operator_ledger_path,
            exits=exits,
            killswitch_path=killswitch_path,
        )
    )
    return 0
