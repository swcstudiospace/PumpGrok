"""Day-scoped counters in the ledger fold (paper-engine.md 5.5).

``counters.trades_today`` counts ``FillRecorded side=buy`` rows of the
UTC calendar day the fold has reached, attributed by the fill's own
timestamp. A ``DailyRollover`` row records the day's baseline and resets
the counters, but the fold must not depend on that row existing: the
live serve appends none, and a fold that only resets on the row counts
lifetime fills as "today" and latches the daily trade cap forever.
``OrderRejected`` rows never count as trades, on either side of the
boundary.
"""

from __future__ import annotations

from typing import Any

from pumpgrok.ledger.reducer import LedgerState, initial_state, reduce

INITIAL = 10_000
DAY_ONE = "2026-12-04"
DAY_TWO = "2026-12-05"
MINT = "C" * 44


def _genesis() -> LedgerState:
    return initial_state(source="paper", initial_equity_lamports=INITIAL, day_utc="")


def _event(seq: int, ts: str, type_: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "seq": seq,
        "ts_utc": ts,
        "type": type_,
        "correlation_id": "test",
        "payload": payload,
    }


def _buy_fill(seq: int, day: str, *, fee: int = 0, cash_delta: int = -100) -> dict[str, Any]:
    return _event(
        seq,
        f"{day}T12:00:00.000000Z",
        "FillRecorded",
        {
            "source": "paper",
            "side": "buy",
            "mint": MINT,
            "filled_units": 0,
            "cash_delta_lamports": cash_delta,
            "venue_fee_lamports": fee,
            "network_cost_lamports": 0,
        },
    )


def _rejection(seq: int, day: str) -> dict[str, Any]:
    return _event(
        seq,
        f"{day}T12:00:00.000000Z",
        "OrderRejected",
        {
            "source": "paper",
            "order_id": f"ord-{seq}",
            "decision_id": f"dec-{seq}",
            "reason": "max_trades_per_day",
            "detail": "trades_today=20",
            "stage": "ACCEPTED",
            "fees_lamports": 0,
        },
    )


def _fold(rows: list[dict[str, Any]]) -> LedgerState:
    state = _genesis()
    for row in rows:
        state = reduce(state, row)
    return state


def test_buy_fills_count_only_their_utc_day_without_a_rollover_row() -> None:
    state = _fold(
        [
            _buy_fill(1, DAY_ONE, fee=3),
            _buy_fill(2, DAY_ONE, fee=3),
            _buy_fill(3, DAY_TWO, fee=5),
        ]
    )
    assert state.day_utc == DAY_TWO
    assert state.counters.trades_today == 1
    assert state.counters.fees_today_lamports == 5
    # The new day starts from the equity the previous day ended with:
    # two fills at -100 cash each, no positions opened.
    assert state.day_start_equity_lamports == INITIAL - 200


def test_rejections_never_count_as_trades_on_either_side_of_the_boundary() -> None:
    day_one = _fold([_buy_fill(1, DAY_ONE), _rejection(2, DAY_ONE), _rejection(3, DAY_ONE)])
    assert day_one.counters.trades_today == 1
    assert day_one.counters.rejected_today == {"max_trades_per_day": 2}

    day_two = _fold([_buy_fill(1, DAY_ONE), _rejection(2, DAY_ONE), _rejection(3, DAY_TWO)])
    assert day_two.day_utc == DAY_TWO
    assert day_two.counters.trades_today == 0
    assert day_two.counters.rejected_today == {"max_trades_per_day": 1}


def test_explicit_rollover_row_still_applies_its_recorded_baseline() -> None:
    rollover = _event(
        2,
        f"{DAY_TWO}T00:00:01.000000Z",
        "DailyRollover",
        {
            "source": "paper",
            "day_utc": DAY_TWO,
            "day_start_equity_lamports": 12_345,
            "prior_day_json": "",
            "open_positions": [],
        },
    )
    state = _fold([_buy_fill(1, DAY_ONE), rollover, _buy_fill(3, DAY_TWO)])
    assert state.day_utc == DAY_TWO
    assert state.day_start_equity_lamports == 12_345
    assert state.counters.trades_today == 1
