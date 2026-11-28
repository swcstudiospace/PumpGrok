"""LIV-19 latch half, criterion 16 latch half: human-clear halt only."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from pumpgrok.execution.live import mirror as mirror_module
from pumpgrok.execution.live.mirror import (
    HumanClearRequired,
    MirrorError,
    TxFailedLatch,
    check_balances,
    mirror_rows,
)

_MODULE = Path(mirror_module.__file__)


def test_failed_send_latches_human_clear_halt() -> None:
    latch = TxFailedLatch()
    assert latch.is_set is False
    latch.engage("tx failed on chain", "row-7")
    assert latch.is_set is True
    assert latch.reason == "tx failed on chain"


def test_mirror_and_drift_paths_never_clear_the_latch() -> None:
    latch = TxFailedLatch()
    latch.engage("tx failed on chain", "row-7")
    ledger: dict = {}
    mirror_rows(ledger, [{"row_id": "stage-1", "type": "stage", "payload": {}}])
    check_balances(1, 2, {"T": 1}, {"T": 1})
    latch.engage("second failure", "row-8")
    assert latch.is_set is True
    assert latch.reason == "tx failed on chain"
    assert latch.engagements == 2


def test_clear_needs_an_explicit_human_operator() -> None:
    latch = TxFailedLatch()
    latch.engage("tx failed on chain", "row-7")
    with pytest.raises(HumanClearRequired):
        latch.clear(operator="")
    assert latch.is_set is True
    latch.clear(operator="operator-oncall")
    assert latch.is_set is False
    assert latch.reason is None


def test_clear_without_latch_refused() -> None:
    latch = TxFailedLatch()
    with pytest.raises(MirrorError):
        latch.clear(operator="operator-oncall")


def test_engage_inputs_fail_closed() -> None:
    latch = TxFailedLatch()
    with pytest.raises(MirrorError):
        latch.engage("", "row-7")
    with pytest.raises(MirrorError):
        latch.engage("reason", "")
    assert latch.is_set is False


def test_no_auto_clear_path_in_module() -> None:
    tree = ast.parse(_MODULE.read_text(encoding="utf-8"), filename=str(_MODULE))
    clearers = [
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and "clear" in node.name.lower()
    ]
    assert clearers == ["clear"], clearers
    lowered = _MODULE.read_text(encoding="utf-8").lower()
    assert "auto_clear" not in lowered
    assert "autoclear" not in lowered
