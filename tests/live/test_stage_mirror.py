"""LIV-19 mirror half, criterion 16 mirror half: idempotent, drift-checked."""

from __future__ import annotations

import pytest

from pumpgrok.execution.live.mirror import (
    MirrorError,
    check_balances,
    mirror_rows,
    verify_signed_persisted,
)


def _stage_row(row_id: str, kind: str = "stage") -> dict:
    return {"row_id": row_id, "type": kind, "payload": {"by": "test"}}


def test_stage_kill_halt_mirror_idempotently() -> None:
    ledger: dict = {}
    rows = [
        _stage_row("stage-1", "stage"),
        _stage_row("kill-1", "kill"),
        _stage_row("halt-1", "halt"),
    ]
    assert mirror_rows(ledger, rows) == 3
    snapshot = dict(ledger)
    assert mirror_rows(ledger, rows) == 0
    assert ledger == snapshot


def test_changed_row_content_updates_once() -> None:
    ledger: dict = {}
    assert mirror_rows(ledger, [_stage_row("stage-1")]) == 1
    changed = {"row_id": "stage-1", "type": "stage", "payload": {"by": "other"}}
    assert mirror_rows(ledger, [changed]) == 1
    assert mirror_rows(ledger, [changed]) == 0


def test_sol_and_token_drift_flagged() -> None:
    assert not check_balances(100, 100, {"T": 50}, {"T": 50}).diverged
    assert not check_balances(100, 103, {"T": 50}, {"T": 52}, tolerance_lamports=5).diverged
    sol = check_balances(100, 200, {"T": 50}, {"T": 50})
    assert sol.diverged
    tokens = check_balances(100, 100, {"T": 50}, {"T": 500})
    assert tokens.diverged
    missing = check_balances(100, 100, {"T": 50}, {})
    assert missing.diverged


def test_signed_persistence_check() -> None:
    ok, missing = verify_signed_persisted({"a", "b"}, ["a", "b"])
    assert ok and missing == ()
    ok, missing = verify_signed_persisted({"a"}, ["a", "b"])
    assert not ok and missing == ("b",)


def test_mirror_inputs_fail_closed() -> None:
    with pytest.raises(MirrorError):
        mirror_rows(None, [])
    with pytest.raises(MirrorError):
        mirror_rows({}, None)
    with pytest.raises(MirrorError):
        mirror_rows({}, [{"type": "stage"}])
    with pytest.raises(MirrorError):
        mirror_rows({}, [None])
    with pytest.raises(MirrorError):
        check_balances(None, 1, {}, {})
    with pytest.raises(MirrorError):
        check_balances(1, 1, {}, {}, tolerance_lamports=-1)
    with pytest.raises(MirrorError):
        verify_signed_persisted(None, ["a"])
