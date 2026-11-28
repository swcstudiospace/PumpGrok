"""LIV-10 reconcile half, criterion 13 reconcile half: no timers, signature-keyed."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from pumpgrok.execution.live import reconcile as reconcile_module
from pumpgrok.execution.live.reconcile import (
    ChainObservation,
    ReconcileError,
    Resolution,
    SignedRow,
    Verdict,
    reconcile,
    restart_recovery,
    unmatched_chain_keys,
)

_MODULE = Path(reconcile_module.__file__)

_BANNED_IMPORTS = {"time", "threading", "asyncio", "sched"}
_BANNED_NAMES = {"sleep", "Timer", "poll", "setitimer", "alarm"}


def test_non_terminal_resolves_from_matching_chain_row() -> None:
    rows = [SignedRow(row_id="sig-1"), SignedRow(row_id="sig-2")]
    chain = {
        "sig-1": ChainObservation(signature="sig-1", outcome="confirmed"),
        "sig-2": ChainObservation(signature="sig-2", outcome="failed"),
    }
    resolved = reconcile(rows, chain)
    by_id = {item.row_id: item for item in resolved}
    assert by_id["sig-1"].verdict is Verdict.CONFIRMED
    assert by_id["sig-2"].verdict is Verdict.FAILED
    assert all(isinstance(item, Resolution) for item in resolved)


def test_unmatched_chain_activity_never_authorises_send() -> None:
    rows = [SignedRow(row_id="sig-1")]
    chain = {
        "sig-1": ChainObservation(signature="sig-1", outcome="unknown"),
        "foreign-sig": ChainObservation(signature="foreign-sig", outcome="confirmed"),
    }
    resolved = reconcile(rows, chain)
    assert len(resolved) == 1
    assert resolved[0].verdict is Verdict.QUARANTINE
    assert "never-send" in resolved[0].detail
    # Foreign chain activity is reported as ignored, never resolved to a send.
    assert unmatched_chain_keys(rows, chain) == ("foreign-sig",)
    assert all(item.row_id != "foreign-sig" for item in resolved)


def test_restart_recovery_is_idempotent() -> None:
    rows = [SignedRow(row_id="sig-1"), SignedRow(row_id="sig-9")]
    chain = {"sig-1": ChainObservation(signature="sig-1", outcome="confirmed")}
    first = reconcile(rows, chain)
    second = restart_recovery(rows, chain)
    third = restart_recovery(rows, chain)
    assert first == second == third
    by_id = {item.row_id: item for item in third}
    assert by_id["sig-1"].verdict is Verdict.CONFIRMED
    assert by_id["sig-9"].verdict is Verdict.QUARANTINE


def test_missing_inputs_refused() -> None:
    with pytest.raises(ReconcileError):
        reconcile(None, {})
    with pytest.raises(ReconcileError):
        reconcile([], None)
    with pytest.raises(ReconcileError):
        reconcile([SignedRow(row_id="")], {})
    assert reconcile([], {}) == ()


def test_no_timer_or_sleep_symbols_in_module() -> None:
    tree = ast.parse(_MODULE.read_text(encoding="utf-8"), filename=str(_MODULE))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imported.add(node.module.split(".")[0])
    assert not (imported & _BANNED_IMPORTS), imported & _BANNED_IMPORTS
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
    assert not (names & _BANNED_NAMES), names & _BANNED_NAMES
