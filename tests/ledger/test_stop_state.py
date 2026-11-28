"""LIV-05, criterion 2: the no_active_stop reader folds halt, kill, breakers
and strategy kills read-only; an unreadable ledger is unmet, never raised."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from pumpgrok.ledger.stop_state import STOP_ROW_TYPES, StopReport, no_active_stop
from pumpgrok.ledger.store import LedgerStore

_TS = "2026-01-01T00:00:00Z"


def _store(tmp_path: Path) -> LedgerStore:
    return LedgerStore(tmp_path / "ledger.sqlite")


def _append(
    store: LedgerStore, type: str, payload: dict[str, Any], idem: str
) -> None:
    store.append(
        ts_utc=_TS,
        source="paper",
        correlation_id=f"stop-test-{idem}",
        idempotency_key=f"stop-test|{idem}",
        type=type,
        payload=payload,
    )


def _halt_payload() -> dict[str, Any]:
    return {
        "source": "paper",
        "reason": "manual",
        "detail": "test halt",
        "equity_lamports": 1_000_000,
        "day_start_equity_lamports": 1_000_000,
    }


def _halt_cleared_payload() -> dict[str, Any]:
    return {
        "source": "paper",
        "reason": "test over",
        "cleared_by": "human:alice",
        "approval_id": "appr-1",
        "note": "",
    }


def _kill_payload() -> dict[str, Any]:
    return {"source": "paper", "origin": "file", "reason": "test kill"}


def _kill_cleared_payload() -> dict[str, Any]:
    return {
        "source": "paper",
        "cleared_by": "human:alice",
        "approval_id": "appr-2",
        "sources_now_clear": ["file"],
    }


def _breaker_payload() -> dict[str, Any]:
    return {
        "source": "paper",
        "breaker": "exec_errors",
        "metric": "errors=5",
        "threshold": "errors<=3",
        "cooldown_s": 60,
    }


def _breaker_reset_payload() -> dict[str, Any]:
    return {"source": "paper", "breaker": "exec_errors", "after_s": 60}


def _strategy_kill_payload(strategy_id: str = "alpha") -> dict[str, Any]:
    return {
        "source": "paper",
        "strategy_id": strategy_id,
        "reason": "test strategy kill",
        "set_by": "human:alice",
    }


def _strategy_kill_cleared_payload(strategy_id: str = "alpha") -> dict[str, Any]:
    return {
        "source": "paper",
        "strategy_id": strategy_id,
        "cleared_by": "human:alice",
        "approval_id": "appr-3",
    }


def test_clean_ledger_has_no_stop(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        report = no_active_stop(store)
        assert isinstance(report, StopReport)
        assert report.met is True
        assert report.stopped is False
        assert report.sources == ()
        assert report.reason == "no stop active"
    finally:
        store.close()


def test_halt_set_reports_stopped(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        _append(store, "HaltSet", _halt_payload(), "halt-1")
        report = no_active_stop(store)
        assert report.met is False
        assert report.stopped is True
        assert "halt" in report.sources
        assert "manual" in report.reason
    finally:
        store.close()


def test_duplicate_halt_rows_stay_stopped(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        _append(store, "HaltSet", _halt_payload(), "halt-1")
        _append(store, "HaltSet", _halt_payload(), "halt-2")
        report = no_active_stop(store)
        assert report.met is False
        assert report.sources == ("halt",)
    finally:
        store.close()


def test_halt_cleared_releases(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        _append(store, "HaltSet", _halt_payload(), "halt-1")
        assert no_active_stop(store).stopped is True
        _append(store, "HaltCleared", _halt_cleared_payload(), "halt-clear-1")
        report = no_active_stop(store)
        assert report.met is True
        assert report.sources == ()
    finally:
        store.close()


def test_kill_latched_reports_stopped(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        _append(store, "KillSwitchSet", _kill_payload(), "kill-1")
        report = no_active_stop(store)
        assert report.met is False
        assert "kill" in report.sources
        assert "test kill" in report.reason
    finally:
        store.close()


def test_kill_cleared_releases(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        _append(store, "KillSwitchSet", _kill_payload(), "kill-1")
        _append(store, "KillSwitchCleared", _kill_cleared_payload(), "kill-clear-1")
        assert no_active_stop(store).met is True
    finally:
        store.close()


def test_breaker_open_reports_stopped(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        _append(store, "BreakerTripped", _breaker_payload(), "breaker-1")
        report = no_active_stop(store)
        assert report.met is False
        assert "breaker:exec_errors" in report.sources
    finally:
        store.close()


def test_breaker_reset_releases(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        _append(store, "BreakerTripped", _breaker_payload(), "breaker-1")
        _append(store, "BreakerReset", _breaker_reset_payload(), "breaker-reset-1")
        assert no_active_stop(store).met is True
    finally:
        store.close()


def test_strategy_kill_stops_only_that_strategy(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        _append(store, "StrategyKillSet", _strategy_kill_payload("alpha"), "sk-1")
        scoped = no_active_stop(store, strategy_id="alpha")
        assert scoped.met is False
        assert "strategy-kill:alpha" in scoped.sources
        other = no_active_stop(store, strategy_id="beta")
        assert other.met is True
        assert other.sources == ()
        unscoped = no_active_stop(store)
        assert unscoped.met is False
        assert "strategy-kill:alpha" in unscoped.sources
    finally:
        store.close()


def test_duplicate_strategy_kill_rows_stay_stopped(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        _append(store, "StrategyKillSet", _strategy_kill_payload("alpha"), "sk-1")
        _append(store, "StrategyKillSet", _strategy_kill_payload("alpha"), "sk-2")
        report = no_active_stop(store, strategy_id="alpha")
        assert report.met is False
        assert report.sources == ("strategy-kill:alpha",)
    finally:
        store.close()


def test_strategy_kill_cleared_releases(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        _append(store, "StrategyKillSet", _strategy_kill_payload("alpha"), "sk-1")
        _append(
            store,
            "StrategyKillCleared",
            _strategy_kill_cleared_payload("alpha"),
            "sk-clear-1",
        )
        assert no_active_stop(store, strategy_id="alpha").met is True
    finally:
        store.close()


def test_unreadable_ledger_is_unmet_and_never_raises(tmp_path: Path) -> None:
    missing = no_active_stop(None)
    assert missing.met is False
    assert missing.stopped is True
    assert "ledger" in missing.sources
    assert "no ledger store configured" in missing.reason

    class _BoomStore:
        def read(self, **kwargs: Any) -> list[dict[str, Any]]:
            raise sqlite3.DatabaseError("file is not a database")

    boom = no_active_stop(_BoomStore())
    assert boom.met is False
    assert boom.stopped is True
    assert boom.sources == ("ledger",)
    assert "DatabaseError" in boom.reason

    class _JunkStore:
        def read(self, **kwargs: Any) -> Any:
            return {"not": "a list"}

    junk = no_active_stop(_JunkStore())
    assert junk.met is False
    assert junk.sources == ("ledger",)
    assert "unreadable" in junk.reason


def test_corrupt_stop_row_is_a_stop_not_a_raise() -> None:
    class _CorruptStore:
        def read(self, **kwargs: Any) -> list[dict[str, Any]]:
            return [{"seq": 7, "type": "HaltSet", "payload": "boom"}]

    report = no_active_stop(_CorruptStore())
    assert report.met is False
    assert report.stopped is True
    assert "corrupt" in report.sources
    assert "seq 7" in report.reason


def test_kill_latch_file_engages_without_ledger_rows(tmp_path: Path) -> None:
    store = _store(tmp_path)
    latch = tmp_path / "KILLSWITCH"
    try:
        assert no_active_stop(store, killswitch_path=latch).met is True
        latch.write_text("manual test latch")
        report = no_active_stop(store, killswitch_path=latch)
        assert report.met is False
        assert report.sources == ("kill-latch",)
        assert str(latch) in report.reason
    finally:
        store.close()


def test_kill_env_engages_without_ledger_rows(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        assert no_active_stop(store, env={}).met is True
        assert no_active_stop(store, env={"PUMPGROK_KILLSWITCH": "0"}).met is True
        report = no_active_stop(store, env={"PUMPGROK_KILLSWITCH": "1"})
        assert report.met is False
        assert report.sources == ("kill-env",)
    finally:
        store.close()


def test_reader_does_not_mutate_the_ledger(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        _append(store, "HaltSet", _halt_payload(), "halt-1")
        before = store.count()
        no_active_stop(store)
        no_active_stop(store, strategy_id="alpha")
        assert store.count() == before
    finally:
        store.close()


def test_stop_row_types_cover_all_four_sources() -> None:
    assert set(STOP_ROW_TYPES) == {
        "HaltSet",
        "HaltCleared",
        "KillSwitchSet",
        "KillSwitchCleared",
        "BreakerTripped",
        "BreakerReset",
        "StrategyKillSet",
        "StrategyKillCleared",
    }
