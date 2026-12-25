"""Exit rules over the ledger's open paper positions (STRUCT-003, PAPER-007, TOOL-009).

Each exit-seat pass folds the ledger into open positions, reads the curve at the
cycle's clock, and runs the ported rules (``engine/exits.py``) through the ported
``PositionWatcher``. A rule that fires is handed to ``place_sell``, which submits
one sell through the exit seat's granted ``exec.place``. A sell the venue reports
``unknown`` is never retried: that position is held out of later passes (R18,
single-send), so the desk does not sell it twice.
A confirmed paper slippage rejection leaves the position eligible for a fresh
rule decision on the next pass. It never resubmits the rejected order.
A sell that raises is recorded with status ``error``; the pass goes on to the later positions.
It is offered again on the next pass. After ``EXIT_HOLD_AFTER`` consecutive failures the
exit is a persisted ``held`` node: it is escalated once and reproposed every
``EXIT_RETRY_S`` seconds, or at once after a human resumes the exit seat. An ``unknown``
sell is held with no retry time, so only that human resume reproposes it, even after a
restart. A sell the venue answers clears the node.

A position whose curve has completed (graduated) cannot take an ordinary order, so
it is closed first, at its last pre-graduation reserves, with reason ``graduated``.

A position open when the recorded timeline crosses a dataset gap is never carried
across it: ``flatten_at_gap`` force-closes it through the adapter's gap flatten
(last observed value, policy haircut), with reason ``gap_flatten`` (BT-11).

A position is identified by its opening ``PositionOpened`` sequence, not only its
mint. A re-entry in the same mint therefore starts a new position with a fresh entry
and peak; it never inherits the peak of the trade it replaced.

Peaks for the trailing stop ratchet in memory during the run and persist
through the ``MarkToMarket`` rows the serve loop writes (the reducer ratchets
``price_peak`` from each row's ``spot``; existing R32 type, no new event). A
restart restores them from the ledger fold in ``sync`` before the first exit
check, so the trailing stop does not re-learn from the next curve read.

A ticket with a sell pending in the ledger cannot be claimed again, including
after a restart and even if it has no strategy attribution.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from pumpgrok.config.settings import ExitsSettings
from pumpgrok.core.errors import OrderRejectedError, OrderUnknownError
from pumpgrok.engine.exits import restore_peak
from pumpgrok.engine.models import PRICE_SCALE, ExitPosition
from pumpgrok.engine.watcher import PositionWatcher
from pumpgrok.execution.curve_math import spot
from pumpgrok.execution.deposits import position_deposits_by_seq
from pumpgrok.ledger.reducer import LedgerState, initial_state, reduce
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import Clock, parse_ts_utc
from pumpgrok.replay.sources import FixtureCurveSource
from pumpgrok.supervisor.phase_nodes import Phase, read_node, write_node
from pumpgrok.supervisor.seat_relay import append_escalation
from pumpgrok.supervisor.seat_restart import resume_after

__all__ = ["ExitRules", "GapFlatten", "GraduateClose", "LedgerExitBook", "PlaceSell", "RuleSell"]

log = logging.getLogger(__name__)

EXIT_SEAT = "bot-06-exit"
#: Consecutive failed sells before an exit is held and escalated.
EXIT_HOLD_AFTER = 3
#: A held exit is reproposed on this cadence: protection is delayed, never abandoned.
EXIT_RETRY_S = 30.0

#: ``(mint, ticket_id, token_units, rule)`` -> the place tool's output payload.
PlaceSell = Callable[[str, str, int, str], Awaitable[dict[str, Any]]]

#: ``(mint, last_s, last_t)`` -> the PositionClosed row, or None when no position is open.
GraduateClose = Callable[[str, int, int], Awaitable[dict[str, Any] | None]]

#: ``(mint)`` -> the PositionClosed row, or None when no position is open.
GapFlatten = Callable[[str], Awaitable[dict[str, Any] | None]]


def _scaled_price(lamports_per_token: Decimal) -> int:
    """Lamports-per-token quote to the integer ``PRICE_SCALE`` price (INT-01)."""
    return int((lamports_per_token * PRICE_SCALE).to_integral_value(rounding=ROUND_HALF_UP))


def _track_sell(event: Mapping[str, Any], sells: dict[str, str], settled: set[str]) -> None:
    """Record each sell order's ticket, and each order that has an outcome row."""
    body = event.get("payload")
    if not isinstance(body, dict):
        return
    order_id = str(body.get("order_id", ""))
    if event["type"] == "OrderPlaced" and body.get("side") == "sell":
        sells[order_id] = str(body.get("ticket_id", ""))
    elif event["type"] in ("FillRecorded", "OrderRejected"):
        settled.add(order_id)


def exit_deadline(position: ExitPosition, cfg: ExitsSettings) -> float | None:
    """When the max-hold rule fires for an open position; None when it has no time limit.

    The same test ``exit_signal`` applies: the rule fires once the clock reaches the deadline.
    The deadline is the opening time plus the hold cap, read from the ledger's PositionOpened
    row, so a restart re-arms the deadline the position was opened with.
    """
    if not cfg.max_hold_seconds or not position.opened_at:
        return None
    return position.opened_at + cfg.max_hold_seconds


@dataclass(frozen=True)
class RuleSell:
    """One rule-fired sell (or graduation close) and what the venue answered."""

    mint: str
    rule: str
    status: str
    reason: str


@dataclass
class LedgerExitBook:
    """``PositionBook`` over the ledger, peaks restored from the fold on restart."""

    exits: ExitsSettings
    _positions: dict[str, ExitPosition] = field(default_factory=dict)
    _tickets: dict[str, str] = field(default_factory=dict)
    #: mint -> the ``PositionOpened`` sequence of the position currently tracked.
    _identity: dict[str, int] = field(default_factory=dict)
    #: (mint, opening sequence) pairs whose sell the venue left unknown.
    _held_out: set[tuple[str, int]] = field(default_factory=set)
    #: Ticket ids already sold by this book: the no-double-sell filter (15-06).
    _sold_tickets: set[str] = field(default_factory=set)
    #: Tickets whose sell is pending: placed, with no fill or rejection yet.
    _strategy_pending: set[str] = field(default_factory=set)
    #: Incremental fold cache for ``sync``: the store folded, the folded
    #: state, the seq it is folded through, and the sell tracking folded
    #: alongside it. The ledger is append-only and the fold is sequential,
    #: so folding only the rows appended since the last sync rebuilds the
    #: identical book; a different store or a shrunken ledger restarts it.
    _fold_store: LedgerStore | None = None
    _fold_state: LedgerState | None = None
    _fold_seq: int = 0
    _fold_opened_seq: dict[str, int] = field(default_factory=dict)
    _fold_sells: dict[str, str] = field(default_factory=dict)
    _fold_settled: set[str] = field(default_factory=set)

    @property
    def positions(self) -> dict[str, ExitPosition]:
        return self._positions

    def claim_ticket(self, ticket_id: str) -> bool:
        """Claim one ticket for an exit sell; False when already sold.

        The filter keys on ticket attribution (15-02): the ticket names the
        position's origin, so two strategies racing the same ticket position
        produce exactly one sell. A re-entry opens a new ticket and is
        unaffected.
        """
        if ticket_id in self._sold_tickets or ticket_id in self._strategy_pending:
            return False
        self._sold_tickets.add(ticket_id)
        return True

    def release_ticket(self, ticket_id: str) -> None:
        """Release a claimed ticket after a failed sell, so the next pass retries it."""
        self._sold_tickets.discard(ticket_id)

    @property
    def exit_config(self) -> ExitsSettings:
        return self.exits

    @property
    def poll_seconds(self) -> float:
        return self.exits.stop_loss_poll_seconds

    def persist(self) -> None:
        """No direct write: peaks persist through the serve loop's ``MarkToMarket`` rows."""

    def ticket(self, mint: str) -> str:
        return self._tickets[mint]

    def exit_node(self, mint: str) -> str:
        """Phase node id of the tracked position's exit (one per opening)."""
        return f"exit|{mint}|{self._identity.get(mint, 0)}"

    def hold_out(self, mint: str) -> None:
        """Stop offering the tracked position in ``mint`` whose sell the venue left unknown."""
        self._held_out.add((mint, self._identity[mint]))

    def strategy_sell_pending(self, mint: str) -> bool:
        """Whether the tracked ticket has a sell still pending."""
        return self._tickets.get(mint) in self._strategy_pending

    def exit_deadlines(self) -> dict[str, float]:
        """Each tracked position's max-hold deadline, by mint (see ``exit_deadline``)."""
        deadlines: dict[str, float] = {}
        for mint, position in self._positions.items():
            deadline = exit_deadline(position, self.exits)
            if deadline is not None:
                deadlines[mint] = deadline
        return deadlines

    def sync(self, store: LedgerStore) -> None:
        """Rebuild the open positions from the ledger, one tracked position per mint.

        The peak carries over only while the opening sequence is unchanged; a fresh
        track (restart, or a re-entry after a close) restores the peak persisted in
        the fold's ``MarkToMarket`` spots via ``restore_peak`` before the first
        exit check runs. Entry, amount, opening time and ticket are refreshed
        from the ledger on every pass.
        """
        count = store.count()
        if self._fold_store is not store or self._fold_state is None or count < self._fold_seq:
            self._fold_store = store
            self._fold_state = initial_state(source="replay", initial_equity_lamports=0, day_utc="")
            self._fold_seq = 0
            self._fold_opened_seq = {}
            self._fold_sells = {}
            self._fold_settled = set()
        if count > self._fold_seq:
            deposits = position_deposits_by_seq(store)
            state = self._fold_state
            for event in store.read(since_seq=self._fold_seq + 1, limit=None):
                if event["type"] == "PositionOpened":
                    self._fold_opened_seq[str(event["payload"]["mint"])] = int(event["seq"])
                state = reduce(state, event, deposits)
                _track_sell(event, self._fold_sells, self._fold_settled)
                self._fold_seq = int(event["seq"])
            self._fold_state = state
        state = self._fold_state
        opened_seq = self._fold_opened_seq
        sells = self._fold_sells
        settled = self._fold_settled
        self._strategy_pending = {ticket for order, ticket in sells.items() if order not in settled}
        fresh: dict[str, ExitPosition] = {}
        identity: dict[str, int] = {}
        for mint, view in state.positions.items():
            if view.token_units <= 0:
                continue
            seq = opened_seq.get(mint, 0)
            if (mint, seq) in self._held_out:
                continue
            entry = _scaled_price(view.price_entry)
            persisted = restore_peak(entry, view.price_peak)
            prior = self._positions.get(mint)
            same_position = prior is not None and self._identity.get(mint) == seq
            if same_position and prior is not None:
                peak = max(prior.peak_price, persisted)
            else:
                peak = persisted
            fresh[mint] = ExitPosition(
                mint=mint,
                entry_price=entry,
                peak_price=peak,
                token_amount=int(view.token_units),
                opened_at=parse_ts_utc(view.opened_ts_utc),
            )
            identity[mint] = seq
            self._tickets[mint] = view.ticket_id
        self._positions = fresh
        self._identity = identity


class ExitRules:
    """One run's exit rules: the ported watcher wired to the ledger, curve reads and sells."""

    def __init__(
        self,
        *,
        store: LedgerStore,
        curves: FixtureCurveSource,
        exits: ExitsSettings,
        clock: Clock,
        place_sell: PlaceSell,
        graduate: GraduateClose | None = None,
        gap_flatten: GapFlatten | None = None,
        source: str = "paper",
    ) -> None:
        self._store = store
        self._source = source
        self._clock = clock
        self._curves = curves
        self._place_sell = place_sell
        self._graduate = graduate
        self._gap_flatten = gap_flatten
        self._book = LedgerExitBook(exits)
        self._sold: list[RuleSell] = []
        self._slippage_rejections: set[str] = set()
        #: (resume floor, ledger head) -> resume verdict: one bounded scan per tick.
        self._resume_cache: dict[tuple[int, int], bool] = {}
        self._watcher = PositionWatcher(self._book, self._price, self._sell, clock)

    def reload_exits(self, exits: ExitsSettings) -> None:
        """Replace the exit thresholds; peaks, held-out sells and open positions carry over."""
        self._book.exits = exits

    async def _price(self, mint: str) -> int | None:
        """The curve's price at ``PRICE_SCALE``, or None when there is no quote.

        None is no quote: the watcher holds the position, with no sell and no peak change.
        A real zero price is a quote and stays 0.
        """
        snapshot = await self._curves.curve(mint)
        if snapshot is None or snapshot.t_units <= 0:
            return None
        return _scaled_price(spot(snapshot.s_lamports, snapshot.t_units))

    def _deferred(self, node_id: str) -> bool:
        """Whether a held exit must not be offered yet.

        An unreadable node does not block: protecting the position outranks bookkeeping.
        """
        try:
            node = read_node(self._store, node_id)
            if node is None or node["phase"] != "held":
                return False
            floor = int(node["floor"])
            # Bounded lookup: only notes after the hold floor can resume it, so
            # read just those (memoized per floor/head) instead of the full ledger.
            key = (floor, self._store.count())
            resumed = self._resume_cache.get(key)
            if resumed is None:
                notes = self._store.read(
                    since_seq=floor + 1, types=["JournalNote"], limit=None
                )
                resumed = resume_after(notes, EXIT_SEAT, floor)
                self._resume_cache[key] = resumed
            if resumed:
                write_node(self._store, node_id, "active", failures=0)
                return False
            resume_at = node["resume_at"]
            return resume_at is None or self._clock.now() < float(resume_at)
        except Exception as exc:
            log.warning("exit node %s unreadable: %s", node_id, exc)
            return False

    def _hold(self, node_id: str, *, rule: str, reason: str, failures: int, retry: bool) -> None:
        write_node(
            self._store,
            node_id,
            "held",
            rule=rule,
            reason=reason,
            failures=failures,
            floor=self._store.count(),
            resume_at=self._clock.now() + EXIT_RETRY_S if retry else None,
        )

    def _sell_failed(self, node_id: str, mint: str, rule: str, error: str) -> None:
        """Count one raised sell; hold and escalate at ``EXIT_HOLD_AFTER`` in a row."""
        try:
            node = read_node(self._store, node_id)
            if node is not None and node["phase"] == "held" and node.get("resume_at") is None:
                # An unknown sell is held for a human resume only. A raised
                # sell must not downgrade that hold to active: the next pass
                # would resend without a resume and break single-send.
                return
            failures = int(node.get("failures", 0)) + 1 if node else 1
            if failures < EXIT_HOLD_AFTER:
                write_node(self._store, node_id, "active", rule=rule, failures=failures)
                return
            self._hold(node_id, rule=rule, reason=error, failures=failures, retry=True)
            if failures == EXIT_HOLD_AFTER:
                append_escalation(
                    self._store,
                    self._clock,
                    kind="exit_held",
                    seat=EXIT_SEAT,
                    detail=f"{rule} sell of {mint} held after {failures} failures: {error}",
                    source=self._source,
                    correlation_id="desk",
                )
        except Exception as exc:
            log.warning("exit node %s not recorded: %s", node_id, exc)

    def _sell_answered(self, node_id: str, rule: str, status: str) -> None:
        """Record the venue's answer: ``unknown`` holds for a human, anything else clears."""
        try:
            if status == "unknown":
                self._hold(node_id, rule=rule, reason="unknown", failures=0, retry=False)
            elif read_node(self._store, node_id) is not None:
                phase: Phase = "landed" if status == "filled" else "active"
                write_node(self._store, node_id, phase, rule=rule, status=status, failures=0)
        except Exception as exc:
            log.warning("exit node %s not recorded: %s", node_id, exc)

    async def _sell(self, position: ExitPosition, price: int, reason: str) -> None:
        if self._book.strategy_sell_pending(position.mint):
            log.info("%s: a sell is pending; no second sell", position.mint[:8])
            return
        node_id = self._book.exit_node(position.mint)
        if self._deferred(node_id):
            return
        ticket = self._book.ticket(position.mint)
        if not self._book.claim_ticket(ticket):
            return
        try:
            result = await self._place_sell(
                position.mint, ticket, int(position.token_amount), reason
            )
        except (OrderUnknownError, TimeoutError) as exc:
            result = {"status": "unknown", "reason": str(exc)}
        except OrderRejectedError as exc:
            result = {"status": "rejected", "reason": str(exc)}
        except Exception as exc:
            # One failing sell must not end the pass: later positions are still checked.
            # The position is not held out and the ticket claim is released, so a later
            # pass offers it again (on the held cadence once it keeps failing).
            name = type(exc).__name__
            log.warning("sell of %s failed: %s", position.mint[:8], name)
            self._book.release_ticket(ticket)
            self._sell_failed(node_id, position.mint, reason, name)
            self._sold.append(
                RuleSell(mint=position.mint, rule=reason, status="error", reason=name)
            )
            return
        status = str(result["status"])
        refusal = str(result.get("reason") or "")
        self._sell_answered(node_id, reason, status)
        if status == "unknown":
            self._book.hold_out(position.mint)
        elif status == "rejected" and (
            refusal == "slippage_exceeded"
            or refusal.startswith("slippage_exceeded at CONFIRMING: ")
        ):
            # Replay returns the code and the paper feed formats OrderRejectedError.
            # Keep the claim until this pass finishes, including competing rules.
            self._slippage_rejections.add(ticket)
        self._sold.append(
            RuleSell(
                mint=position.mint,
                rule=reason,
                status=status,
                reason=refusal,
            )
        )

    async def _close_graduated(self) -> None:
        """Close each open position whose curve completed, at its last open reserves.

        The adapter refuses ordinary orders on a completed curve, rule sells included,
        so this runs before the ordinary rules and the position closes as ``graduated``.
        """
        if self._graduate is None:
            return
        for mint in list(self._book.positions):
            if self._book.strategy_sell_pending(mint):
                continue
            snapshot = await self._curves.curve(mint)
            if snapshot is None or not snapshot.complete:
                continue
            reserves = self._curves.last_open_reserves(mint)
            if reserves is None:
                continue
            node_id = self._book.exit_node(mint)
            if self._deferred(node_id):
                continue
            ticket = self._book.ticket(mint)
            if not self._book.claim_ticket(ticket):
                continue
            try:
                row = await self._graduate(mint, reserves[0], reserves[1])
            except Exception as exc:
                # One failing close must not end the pass: later positions are still closed.
                name = type(exc).__name__
                log.warning("graduation close of %s failed: %s", mint[:8], name)
                self._book.release_ticket(ticket)
                self._sell_failed(node_id, mint, "graduated", name)
                self._sold.append(
                    RuleSell(mint=mint, rule="graduated", status="error", reason=name)
                )
                continue
            if row is not None:
                self._sell_answered(node_id, "graduated", "filled")
                self._sold.append(RuleSell(mint=mint, rule="graduated", status="filled", reason=""))

    def holding(self) -> bool:
        """Whether any open paper position is held right now (reads the ledger, no sells)."""
        self._book.sync(self._store)
        return bool(self._book.positions)

    async def flatten_at_gap(self) -> list[RuleSell]:
        """Force-close every open position at the gap (BT-11 gap policy).

        Called by the replay composition when the recorded timeline crosses a
        silence beyond the gap threshold: no position is carried across a gap.
        Each close goes through the injected adapter flatten, which values the
        position at its last observed price with the policy haircut. Without
        an injected flatten this is a no-op, so non-replay callers are
        unchanged. Returns the closes it booked.
        """
        if self._gap_flatten is None:
            return []
        self._book.sync(self._store)
        sold: list[RuleSell] = []
        try:
            for mint in list(self._book.positions):
                if self._book.strategy_sell_pending(mint):
                    continue
                # A held exit (incl. an unknown sell awaiting a human resume) must
                # not be flattened either: a second sell would break single-send.
                node_id = self._book.exit_node(mint)
                if self._deferred(node_id):
                    continue
                ticket = self._book.ticket(mint)
                if not self._book.claim_ticket(ticket):
                    continue
                try:
                    row = await self._gap_flatten(mint)
                except Exception as exc:
                    # One failing close must not end the pass: later positions are still closed.
                    name = type(exc).__name__
                    log.warning("gap flatten of %s failed: %s", mint[:8], name)
                    self._book.release_ticket(ticket)
                    self._sell_failed(node_id, mint, "gap_flatten", name)
                    sold.append(
                        RuleSell(mint=mint, rule="gap_flatten", status="error", reason=name)
                    )
                    continue
                if row is not None:
                    self._sell_answered(node_id, "gap_flatten", "filled")
                    sold.append(RuleSell(mint=mint, rule="gap_flatten", status="filled", reason=""))
        finally:
            self._book.sync(self._store)
        return sold

    async def check(self, now: float) -> list[RuleSell]:
        """One pass over the open positions at ``now``; returns the sells it placed."""
        self._book.sync(self._store)
        self._sold = []
        try:
            await self._close_graduated()
            self._book.sync(self._store)
            await self._watcher.check_once(now)
        finally:
            # The book is rebuilt from the ledger even when the pass raised, so the in-memory
            # positions match the rows the sells wrote.
            self._book.sync(self._store)
            for ticket in self._slippage_rejections:
                self._book.release_ticket(ticket)
            self._slippage_rejections.clear()
        return list(self._sold)
