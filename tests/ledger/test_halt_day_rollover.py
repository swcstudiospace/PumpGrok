"""Day scope of a ``daily_loss`` halt in the fold and the stop reader.

The 5% daily-loss floor is a per-day limit: a ``HaltSet`` with reason
``daily_loss`` belongs to the UTC day it was set on and releases when the
fold reaches a strictly later UTC day — the same crossing that resets
the ``*_today`` counters (operator decision, 2026-12-08; INV-R-05 as
amended). The release is a fold view only: no ``HaltCleared`` row is
appended. Every other halt — human-set, drawdown, any other reason —
stays latched across the boundary until an explicit ``HaltCleared``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pumpgrok.ledger.reducer import LedgerState, initial_state, reduce
from pumpgrok.ledger.stop_state import no_active_stop
from pumpgrok.ledger.store import LedgerStore

INITIAL = 10_000_000_000
DAY_ONE = "2026-12-05"
DAY_TWO = "2026-12-06"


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


def _halt_set(seq: int, day: str, reason: str, *, time: str = "14:45:41") -> dict[str, Any]:
    return _event(
        seq,
        f"{day}T{time}.000000Z",
        "HaltSet",
        {
            "source": "paper",
            "reason": reason,
            "detail": "test halt",
            "equity_lamports": INITIAL,
            "day_start_equity_lamports": INITIAL,
            "set_by": "risk_engine",
        },
    )


def _note(seq: int, day: str, *, time: str = "01:00:00") -> dict[str, Any]:
    return _event(
        seq,
        f"{day}T{time}.000000Z",
        "JournalNote",
        {"source": "paper", "seat": "desk", "note_kind": "note", "text": "tick", "refs": []},
    )


def _rollover_row(seq: int, day: str) -> dict[str, Any]:
    return _event(
        seq,
        f"{day}T00:00:01.000000Z",
        "DailyRollover",
        {
            "source": "paper",
            "day_utc": day,
            "day_start_equity_lamports": INITIAL,
            "prior_day_json": "",
            "open_positions": [],
        },
    )


def _fold(rows: list[dict[str, Any]]) -> LedgerState:
    state = _genesis()
    for row in rows:
        state = reduce(state, row)
    return state


def test_daily_loss_halt_releases_when_fold_crosses_into_next_day() -> None:
    state = _fold([_halt_set(1, DAY_ONE, "daily_loss"), _note(2, DAY_TWO)])
    assert state.day_utc == DAY_TWO
    assert state.halt.active is False


def test_daily_loss_halt_releases_on_rollover_row_for_next_day() -> None:
    state = _fold([_halt_set(1, DAY_ONE, "daily_loss"), _rollover_row(2, DAY_TWO)])
    assert state.day_utc == DAY_TWO
    assert state.halt.active is False


def test_daily_loss_halt_still_active_later_the_same_day() -> None:
    state = _fold([_halt_set(1, DAY_ONE, "daily_loss"), _note(2, DAY_ONE, time="23:59:59")])
    assert state.day_utc == DAY_ONE
    assert state.halt.active is True
    assert state.halt.reason == "daily_loss"


def test_drawdown_halt_stays_latched_across_the_boundary() -> None:
    state = _fold([_halt_set(1, DAY_ONE, "drawdown"), _note(2, DAY_TWO)])
    assert state.day_utc == DAY_TWO
    assert state.halt.active is True
    assert state.halt.reason == "drawdown"


def test_manual_halt_stays_latched_across_the_boundary() -> None:
    state = _fold([_halt_set(1, DAY_ONE, "manual"), _rollover_row(2, DAY_TWO)])
    assert state.halt.active is True
    assert state.halt.reason == "manual"


def test_earlier_day_event_never_releases_a_daily_loss_halt() -> None:
    # The fold only rolls forward: an out-of-order row from an earlier
    # day than the halt's set day leaves the halt latched.
    state = _fold([_halt_set(1, DAY_TWO, "daily_loss"), _note(2, DAY_ONE)])
    assert state.halt.active is True
    assert state.halt.reason == "daily_loss"


def _store(tmp_path: Path) -> LedgerStore:
    return LedgerStore(tmp_path / "ledger.sqlite")


def _append(store: LedgerStore, ts: str, type_: str, payload: dict[str, Any], idem: str) -> None:
    store.append(
        ts_utc=ts,
        source="paper",
        correlation_id=f"halt-rollover-{idem}",
        idempotency_key=f"halt-rollover|{idem}",
        type=type_,
        payload=payload,
    )


def _halt_payload(reason: str) -> dict[str, Any]:
    return {
        "source": "paper",
        "reason": reason,
        "detail": "test halt",
        "equity_lamports": INITIAL,
        "day_start_equity_lamports": INITIAL,
        "set_by": "risk_engine",
    }


def _note_payload() -> dict[str, Any]:
    return {"source": "paper", "seat": "desk", "note_kind": "note", "text": "tick", "refs": []}


def test_stop_reader_releases_daily_loss_once_ledger_reaches_next_day(
    tmp_path: Path,
) -> None:
    # No later stop row exists: the reader learns the ledger's day from
    # its newest row (a plain journal note) and releases the halt.
    store = _store(tmp_path)
    try:
        _append(store, f"{DAY_ONE}T14:45:41.000000Z", "HaltSet", _halt_payload("daily_loss"), "h1")
        _append(store, f"{DAY_TWO}T01:00:00.000000Z", "JournalNote", _note_payload(), "n1")
        report = no_active_stop(store)
        assert report.met is True
        assert report.stopped is False
    finally:
        store.close()


def test_stop_reader_releases_daily_loss_at_a_later_stop_row(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        _append(store, f"{DAY_ONE}T14:45:41.000000Z", "HaltSet", _halt_payload("daily_loss"), "h1")
        _append(
            store,
            f"{DAY_TWO}T00:30:00.000000Z",
            "BreakerReset",
            {"source": "paper", "breaker": "exec_errors", "after_s": 60},
            "b1",
        )
        report = no_active_stop(store)
        assert report.met is True
        assert report.stopped is False
    finally:
        store.close()


def test_stop_reader_keeps_daily_loss_halt_on_the_same_day(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        _append(store, f"{DAY_ONE}T14:45:41.000000Z", "HaltSet", _halt_payload("daily_loss"), "h1")
        _append(store, f"{DAY_ONE}T23:00:00.000000Z", "JournalNote", _note_payload(), "n1")
        report = no_active_stop(store)
        assert report.met is False
        assert report.stopped is True
        assert "daily_loss" in report.reason
    finally:
        store.close()


def test_stop_reader_keeps_drawdown_halt_across_the_boundary(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        _append(store, f"{DAY_ONE}T14:45:41.000000Z", "HaltSet", _halt_payload("drawdown"), "h1")
        _append(store, f"{DAY_TWO}T01:00:00.000000Z", "JournalNote", _note_payload(), "n1")
        report = no_active_stop(store)
        assert report.met is False
        assert report.stopped is True
        assert "drawdown" in report.reason
    finally:
        store.close()
