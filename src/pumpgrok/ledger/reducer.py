"""Pure ledger fold: reduce(state, event) -> state (paper-engine.md 3.4, R26).

Total: unknown event types are recorded in ``state.unknown_events`` and
otherwise ignored, so a newer process can read an older ledger and vice
versa. No I/O, no clock, no randomness; the same event list always folds to
the same state.

Day scope: the ``*_today`` counters belong to the UTC calendar day of the
events being folded (paper-engine.md 5.5: day attribution uses the event
timestamp). As the fold crosses into a later UTC day, the counters reset
and ``day_start_equity_lamports`` becomes the equity at that boundary. A
``DailyRollover`` row still records the explicit baseline for its day and
resets the counters itself; the fold does not depend on that row existing,
so a path that never appends one (the live serve) cannot accumulate
lifetime fills into ``trades_today``.

The same crossing releases a ``daily_loss`` halt set on an earlier day:
the 5% floor is a per-day limit, so its halt belongs to the day it was
set on and self-clears at the UTC day rollover (operator decision,
2026-12-08). The release is a fold view only — no ``HaltCleared`` row is
appended — and every other halt (human-set, drawdown, any other reason)
stays latched until an explicit ``HaltCleared``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from pumpgrok.core.errors import CorruptState
from pumpgrok.ledger.events import MoneyInt, PriceDecimal


class PositionView(BaseModel):
    """One open position derived from fills and marks (paper-engine.md 2.1)."""

    model_config = ConfigDict(frozen=True)

    mint: str
    symbol: str = ""
    creator: str = ""
    ticket_id: str = ""
    correlation_id: str = ""
    price_entry: PriceDecimal = Decimal("0")
    price_peak: PriceDecimal = Decimal("0")
    token_units: MoneyInt = 0
    cost_basis_lamports: MoneyInt = 0
    deposit_lamports: MoneyInt = 0
    fees_lamports: MoneyInt = 0
    opened_ts_utc: str = ""
    last_mtm_lamports: MoneyInt = 0
    last_mtm_venue_fee_lamports: MoneyInt = 0
    last_mtm_ts_utc: str = ""
    mtm_source: str = ""
    mtm_frozen: bool = False


class HaltView(BaseModel):
    model_config = ConfigDict(frozen=True)

    active: bool = False
    reason: str = ""
    since: str = ""


class KillSwitchView(BaseModel):
    model_config = ConfigDict(frozen=True)

    active: bool = False
    source: str = ""
    since: str = ""
    flatten_requested: bool = False


class BreakerView(BaseModel):
    model_config = ConfigDict(frozen=True)

    state: str = "closed"
    since: str = ""
    until: str = ""


class ApprovalView(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: str
    consumed: bool = False


class CountersView(BaseModel):
    model_config = ConfigDict(frozen=True)

    trades_today: MoneyInt = 0
    rejected_today: dict[str, int] = Field(default_factory=dict)
    fees_today_lamports: MoneyInt = 0
    realized_today_lamports: int = 0


class LedgerState(BaseModel):
    """Folded ledger state (paper-engine.md 3.4)."""

    model_config = ConfigDict(frozen=True)

    seq: int = 0
    source: str = "paper"
    day_utc: str = ""
    day_start_equity_lamports: MoneyInt = 0
    peak_equity_lamports: MoneyInt = 0
    cash_lamports: int = 0
    positions: dict[str, PositionView] = Field(default_factory=dict)
    halt: HaltView = Field(default_factory=HaltView)
    kill_switch: KillSwitchView = Field(default_factory=KillSwitchView)
    breakers: dict[str, BreakerView] = Field(default_factory=dict)
    approvals: dict[str, ApprovalView] = Field(default_factory=dict)
    counters: CountersView = Field(default_factory=CountersView)
    last_mtm_ts_utc: str = ""
    unknown_events: list[str] = Field(default_factory=list)
    meta: dict[str, str] = Field(default_factory=dict)
    strategy_kills: dict[str, str] = Field(default_factory=dict)


def initial_state(
    *,
    source: str,
    initial_equity_lamports: int,
    day_utc: str,
) -> LedgerState:
    """Genesis state: cash, day-start and peak all equal initial equity."""
    return LedgerState(
        seq=0,
        source=source,
        day_utc=day_utc,
        day_start_equity_lamports=initial_equity_lamports,
        peak_equity_lamports=initial_equity_lamports,
        cash_lamports=initial_equity_lamports,
    )


def dump_state(state: LedgerState) -> dict[str, Any]:
    """JSON-safe snapshot body (Decimals as strings)."""
    return state.model_dump(mode="json")


def load_state(body: Mapping[str, Any]) -> LedgerState:
    """Restore a snapshotted state; tolerate writer-added ``meta`` keys."""
    return LedgerState.model_validate(dict(body))


def position_value_lamports(pos: PositionView) -> int:
    """Value of one open position: its last mark, or its cost basis until it has one.

    The reducer leaves last_mtm_lamports at zero until the first MarkToMarket, so a
    fresh fill would otherwise read as a loss of its whole cost in every equity view.
    Pricing and close paths read last_mtm_lamports directly; this is valuation only.
    """
    return int(pos.last_mtm_lamports) if pos.last_mtm_ts_utc else int(pos.cost_basis_lamports)


def _equity_lamports(state: LedgerState) -> int:
    """Cash plus open positions at mark-or-cost (the _track_peak valuation)."""
    return int(state.cash_lamports) + sum(
        position_value_lamports(pos) for pos in state.positions.values() if pos.token_units > 0
    )


def _track_peak(state: LedgerState) -> LedgerState:
    equity = _equity_lamports(state)
    if equity > state.peak_equity_lamports:
        return state.model_copy(update={"peak_equity_lamports": equity})
    return state


def roll_halt(halt: HaltView, day: str) -> HaltView:
    """The halt view once the fold's day has reached ``day``.

    A ``daily_loss`` halt belongs to the UTC day it was set on: when the
    fold reaches a strictly later day, the floor has done its day of work
    and the halt releases on its own; the new day re-evaluates the floor
    from its own day-start baseline. Every other halt — human-set,
    drawdown, any other reason — stays latched until an explicit
    ``HaltCleared``. A halt whose set day is unknown never releases here.
    """
    if halt.active and halt.reason == "daily_loss" and halt.since[:10] and halt.since[:10] < day:
        return HaltView(active=False)
    return halt


def _roll_to_event_day(state: LedgerState, event_day: str) -> LedgerState:
    """Move the day-scoped counters to ``event_day`` when the fold crosses into it.

    A later UTC day than the state's resets the ``*_today`` counters and
    takes the current equity as the new day's start. An equal or earlier
    day (and a dayless genesis, which simply adopts the event's day)
    leaves the counters alone, so an explicit ``DailyRollover`` row for
    the same day still applies its own recorded baseline afterwards.
    """
    if not event_day:
        return state
    if not state.day_utc:
        return state.model_copy(update={"day_utc": event_day})
    if event_day <= state.day_utc:
        return state
    return state.model_copy(
        update={
            "day_utc": event_day,
            "day_start_equity_lamports": _equity_lamports(state),
            "counters": CountersView(),
            "halt": roll_halt(state.halt, event_day),
        }
    )


def reduce(
    state: LedgerState,
    event: Mapping[str, Any],
    deposits: Mapping[int, int] | None = None,
) -> LedgerState:
    """Fold one stored row (``read()`` shape) into a new state.

    ``deposits`` maps a PositionOpened seq to the ATA deposit that opening paid, read from the
    position_deposits sidecar. None or {} is legacy: zero deposit. The fold does no I/O.
    """
    type = str(event.get("type", ""))
    payload = event.get("payload")
    row: dict[str, Any] = dict(payload) if isinstance(payload, Mapping) else {}
    seq = int(event.get("seq", 0))
    ts_utc = str(event.get("ts_utc", ""))
    correlation_id = str(event.get("correlation_id", ""))
    if type != "DailyRollover":
        # Day attribution is the event timestamp (paper-engine.md 5.5): a
        # DailyRollover row applies its own baseline in its handler, every
        # other row first rolls the day counters to its own UTC day.
        state = _roll_to_event_day(state, ts_utc[:10])
    if type == "PositionOpened":
        deposit = int((deposits or {}).get(seq, 0))
        opened = _on_position_opened(state, row, ts_utc, correlation_id, deposit)
        return opened.model_copy(update={"seq": seq})
    handler = _HANDLERS.get(type)
    if handler is None:
        return state.model_copy(
            update={
                "seq": seq,
                "unknown_events": [*state.unknown_events, f"{seq}:{type}"],
            }
        )
    updated = handler(state, row, ts_utc, correlation_id)
    return updated.model_copy(update={"seq": seq})


def _on_position_opened(
    state: LedgerState,
    row: dict[str, Any],
    ts_utc: str,
    correlation_id: str,
    deposit_lamports: int,
) -> LedgerState:
    mint = str(row.get("mint", ""))
    if not mint:
        return state
    positions = dict(state.positions)
    positions[mint] = PositionView(
        mint=mint,
        symbol=str(row.get("symbol", "")),
        creator=str(row.get("creator", "")),
        ticket_id=str(row.get("ticket_id", "")),
        correlation_id=correlation_id,
        price_entry=row.get("price_entry", "0"),
        price_peak=row.get("price_entry", "0"),
        token_units=int(row.get("token_units", 0)),
        cost_basis_lamports=int(row.get("cost_basis_lamports", 0)),
        deposit_lamports=deposit_lamports,
        opened_ts_utc=str(row.get("opened_ts_utc", ts_utc)),
    )
    return _track_peak(state.model_copy(update={"positions": positions}))


def _on_position_closed(
    state: LedgerState, row: dict[str, Any], ts_utc: str, _correlation_id: str
) -> LedgerState:
    mint = str(row.get("mint", ""))
    positions = dict(state.positions)
    positions.pop(mint, None)
    counters = state.counters.model_copy(
        update={
            "realized_today_lamports": (
                state.counters.realized_today_lamports + int(row.get("realized_pnl_lamports", 0))
            )
        }
    )
    del ts_utc
    return _track_peak(state.model_copy(update={"positions": positions, "counters": counters}))


def _on_fill(
    state: LedgerState, row: dict[str, Any], _ts_utc: str, _correlation_id: str
) -> LedgerState:
    cash_delta = int(row.get("cash_delta_lamports", 0))
    fee = int(row.get("venue_fee_lamports", 0)) + int(row.get("network_cost_lamports", 0))
    counters = state.counters.model_copy(
        update={
            "fees_today_lamports": state.counters.fees_today_lamports + fee,
        }
    )
    positions = dict(state.positions)
    mint = str(row.get("mint", ""))
    side = str(row.get("side", ""))
    if side == "buy":
        counters = counters.model_copy(update={"trades_today": state.counters.trades_today + 1})
    pos = positions.get(mint)
    if pos is not None:
        if side == "buy":
            positions[mint] = pos.model_copy(
                update={
                    "token_units": pos.token_units + int(row.get("filled_units", 0)),
                    "cost_basis_lamports": pos.cost_basis_lamports - min(cash_delta, 0),
                    "fees_lamports": pos.fees_lamports + fee,
                }
            )
        else:
            filled = int(row.get("filled_units", 0))
            if pos.token_units > 0 and filled > 0:
                remaining = pos.token_units - filled
                # The deposit is not traded: the sold slice's cost excludes it, and it stays
                # whole on the units still held until the full close releases it.
                deposit = pos.deposit_lamports
                reduction = (pos.cost_basis_lamports - deposit) * filled // pos.token_units
                if remaining > 0:
                    # A partial exit books its own slice now; the closing fill's slice is
                    # booked by PositionClosed, so no slice is counted twice.
                    counters = counters.model_copy(
                        update={
                            "realized_today_lamports": (
                                counters.realized_today_lamports + cash_delta - reduction
                            )
                        }
                    )
                    # The sale turns market value into cash: the remaining market value is its
                    # pro-rata share, capped at the last market value less the proceeds, so the
                    # sale alone does not lift equity and a fill below the mark shows as a loss.
                    # The stored venue fee shrinks pro-rata too, so a later close books only
                    # the fee of the units still held.
                    received = cash_delta + int(row.get("network_cost_lamports", 0))
                    market = max(pos.last_mtm_lamports - deposit, 0)
                    share = market * remaining // pos.token_units
                    mark = min(share, max(market - received, 0)) + deposit
                    venue_share = pos.last_mtm_venue_fee_lamports * remaining // pos.token_units
                    positions[mint] = pos.model_copy(
                        update={
                            "token_units": remaining,
                            "cost_basis_lamports": pos.cost_basis_lamports - reduction,
                            "last_mtm_lamports": mark,
                            "last_mtm_venue_fee_lamports": venue_share,
                        }
                    )
                else:
                    # Full close: the deposit's refund is in this fill's cash credit, so it
                    # leaves the position with the last unit. The mark goes to zero with it.
                    positions[mint] = pos.model_copy(
                        update={
                            "token_units": remaining,
                            "cost_basis_lamports": pos.cost_basis_lamports - reduction - deposit,
                            "deposit_lamports": 0,
                            "last_mtm_lamports": 0,
                            "last_mtm_venue_fee_lamports": 0,
                        }
                    )
    return _track_peak(
        state.model_copy(
            update={
                "cash_lamports": state.cash_lamports + cash_delta,
                "counters": counters,
                "positions": positions,
            }
        )
    )


def _on_rejected(
    state: LedgerState, row: dict[str, Any], _ts_utc: str, _correlation_id: str
) -> LedgerState:
    reason = str(row.get("reason", "unknown"))
    rejected = dict(state.counters.rejected_today)
    rejected[reason] = rejected.get(reason, 0) + 1
    counters = state.counters.model_copy(
        update={
            "rejected_today": rejected,
            "fees_today_lamports": (
                state.counters.fees_today_lamports + int(row.get("fees_lamports", 0))
            ),
        }
    )
    return state.model_copy(
        update={
            "cash_lamports": state.cash_lamports - int(row.get("fees_lamports", 0)),
            "counters": counters,
        }
    )


def _on_mtm(
    state: LedgerState, row: dict[str, Any], ts_utc: str, _correlation_id: str
) -> LedgerState:
    positions = dict(state.positions)
    try:
        prices = json.loads(str(row.get("prices_json", "") or "{}"))
    except (ValueError, TypeError):
        prices = {}
    if isinstance(prices, dict):
        for mint, mark in prices.items():
            if not isinstance(mark, dict):
                continue
            pos = positions.get(str(mint))
            if pos is None or pos.mtm_frozen:
                continue
            mtm = int(mark.get("mtm_lamports", pos.last_mtm_lamports))
            venue = int(mark.get("venue_fee_lamports", pos.last_mtm_venue_fee_lamports))
            spot = str(mark.get("spot", "0"))
            try:
                peak = max(Decimal(pos.price_peak), Decimal(spot))
            except (ArithmeticError, ValueError, TypeError) as exc:
                raise CorruptState(
                    f"corrupt mtm spot {spot!r} for {mint}: refusing to keep the old peak"
                ) from exc
            positions[str(mint)] = pos.model_copy(
                update={
                    "last_mtm_venue_fee_lamports": venue,
                    "last_mtm_lamports": mtm,
                    # The snapshot's recorded time, so a silent mint shows its real age.
                    "last_mtm_ts_utc": str(mark.get("ts_utc", ts_utc)),
                    "mtm_source": str(mark.get("source", "curve")),
                    "price_peak": peak,
                }
            )
    return _track_peak(state.model_copy(update={"positions": positions, "last_mtm_ts_utc": ts_utc}))


def _on_halt_set(
    state: LedgerState, row: dict[str, Any], ts_utc: str, _correlation_id: str
) -> LedgerState:
    return state.model_copy(
        update={"halt": HaltView(active=True, reason=str(row.get("reason", "")), since=ts_utc)}
    )


def _on_halt_cleared(state: LedgerState, _row: dict[str, Any], _ts: str, _cid: str) -> LedgerState:
    return state.model_copy(update={"halt": HaltView(active=False)})


def _on_kill_set(
    state: LedgerState, row: dict[str, Any], ts_utc: str, _correlation_id: str
) -> LedgerState:
    return state.model_copy(
        update={
            "kill_switch": KillSwitchView(
                active=True,
                source=str(row.get("origin", "")),
                since=ts_utc,
                flatten_requested=bool(row.get("flatten_requested", False)),
            )
        }
    )


def _on_kill_cleared(state: LedgerState, _row: dict[str, Any], _ts: str, _cid: str) -> LedgerState:
    return state.model_copy(update={"kill_switch": KillSwitchView(active=False)})


def _on_strategy_kill_set(
    state: LedgerState, row: dict[str, Any], _ts: str, _cid: str
) -> LedgerState:
    kills = dict(state.strategy_kills)
    kills[str(row.get("strategy_id", ""))] = str(row.get("reason", ""))
    return state.model_copy(update={"strategy_kills": kills})


def _on_strategy_kill_cleared(
    state: LedgerState, row: dict[str, Any], _ts: str, _cid: str
) -> LedgerState:
    kills = dict(state.strategy_kills)
    kills.pop(str(row.get("strategy_id", "")), None)
    return state.model_copy(update={"strategy_kills": kills})


def _on_breaker_tripped(
    state: LedgerState, row: dict[str, Any], ts_utc: str, _correlation_id: str
) -> LedgerState:
    breakers = dict(state.breakers)
    breakers[str(row.get("breaker", "unknown"))] = BreakerView(state="open", since=ts_utc)
    return state.model_copy(update={"breakers": breakers})


def _on_breaker_reset(
    state: LedgerState, row: dict[str, Any], ts_utc: str, _correlation_id: str
) -> LedgerState:
    breakers = dict(state.breakers)
    breakers[str(row.get("breaker", "unknown"))] = BreakerView(state="closed", since=ts_utc)
    return state.model_copy(update={"breakers": breakers})


def _on_rollover(
    state: LedgerState, row: dict[str, Any], _ts_utc: str, _correlation_id: str
) -> LedgerState:
    day = str(row.get("day_utc", state.day_utc))
    return state.model_copy(
        update={
            "day_utc": day,
            "day_start_equity_lamports": int(
                row.get("day_start_equity_lamports", state.day_start_equity_lamports)
            ),
            "counters": CountersView(),
            "halt": roll_halt(state.halt, day),
        }
    )


def _on_approval(
    state: LedgerState, row: dict[str, Any], _ts_utc: str, _correlation_id: str
) -> LedgerState:
    approvals = dict(state.approvals)
    approval_id = str(row.get("id", ""))
    if approval_id:
        approvals[approval_id] = ApprovalView(
            kind=str(row.get("kind", "")), consumed=bool(row.get("consumed", False))
        )
    return state.model_copy(update={"approvals": approvals})


def _noop(state: LedgerState, _row: dict[str, Any], _ts: str, _cid: str) -> LedgerState:
    return state


_HANDLERS = {
    "PositionClosed": _on_position_closed,
    "FillRecorded": _on_fill,
    "OrderRejected": _on_rejected,
    "MarkToMarket": _on_mtm,
    "HaltSet": _on_halt_set,
    "HaltCleared": _on_halt_cleared,
    "KillSwitchSet": _on_kill_set,
    "KillSwitchCleared": _on_kill_cleared,
    "StrategyKillSet": _on_strategy_kill_set,
    "StrategyKillCleared": _on_strategy_kill_cleared,
    "BreakerTripped": _on_breaker_tripped,
    "BreakerReset": _on_breaker_reset,
    "DailyRollover": _on_rollover,
    "ApprovalRecorded": _on_approval,
    "OrderPlaced": _noop,
    "ConfigChanged": _noop,
    "LiveWriteAttempted": _noop,
    "Escalation": _noop,
    "JournalNote": _noop,
}
