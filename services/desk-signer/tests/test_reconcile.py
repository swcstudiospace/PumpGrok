"""LIV-09, signer side: explicit-trigger reconcile resolves non-terminal frames."""

from __future__ import annotations

from pathlib import Path

import pytest

from desk_signer.reconcile import ReconcileReport, reconcile, recover
from desk_signer.store import SignedStore
from pumpgrok.core.signer_protocol import SendOutcome


class _FixtureChain:
    """Chain fixtures: confirmed and failed refs; everything else is silent."""

    def __init__(self, outcomes: dict[str, SendOutcome]) -> None:
        self._outcomes = outcomes

    def status_of(self, ref: str) -> SendOutcome | None:
        return self._outcomes.get(ref)


def _crashed_store(path: Path) -> SignedStore:
    """Durable state after sends ran but confirmations were lost (restart load)."""
    store = SignedStore(path)
    store.record_signed("f-yes", b"bytes-yes")
    store.mark_unknown("f-yes", "sig-yes")
    store.record_signed("f-no", b"bytes-no")
    store.mark_unknown("f-no", "sig-no")
    store.record_signed("f-silent", b"bytes-silent")
    store.mark_unknown("f-silent", "sig-silent")
    store.record_signed("f-orphan", b"bytes-orphan")
    store.record_signed("f-done", b"bytes-done")
    store.mark_settled("f-done", SendOutcome.CONFIRMED, "sig-done")
    return store


def test_non_terminal_frames_resolve_from_chain_fixtures(tmp_path: Path) -> None:
    store = _crashed_store(tmp_path / "rows.jsonl")
    chain = _FixtureChain({"sig-yes": SendOutcome.CONFIRMED, "sig-no": SendOutcome.FAILED})
    report = reconcile(store, chain)
    assert isinstance(report, ReconcileReport)
    assert report.confirmed == ("f-yes",)
    assert report.failed == ("f-no",)
    assert report.still_pending == ("f-silent", "f-orphan")
    assert store.is_settled("f-yes") is True
    assert store.is_settled("f-no") is True
    assert store.pending_frames() == ("f-silent", "f-orphan")


def test_terminal_frames_are_never_retouched(tmp_path: Path) -> None:
    store = _crashed_store(tmp_path / "rows.jsonl")
    before = store.rows_for("f-done")
    report = reconcile(store, _FixtureChain({"sig-done": SendOutcome.FAILED}))
    assert report.confirmed == ()
    assert report.failed == ()
    assert "f-done" not in report.still_pending
    assert store.rows_for("f-done") == before


def test_restart_recovery_replays_without_resending(tmp_path: Path) -> None:
    path = tmp_path / "rows.jsonl"
    _crashed_store(path)  # the crash: only fsynced rows survive; reload replays them
    recovered = SignedStore(path)
    assert recovered.pending_frames() == ("f-yes", "f-no", "f-silent", "f-orphan")
    chain = _FixtureChain({"sig-yes": SendOutcome.CONFIRMED, "sig-no": SendOutcome.FAILED})
    report = recover(recovered, chain)
    assert report.confirmed == ("f-yes",)
    assert report.failed == ("f-no",)
    assert report.still_pending == ("f-silent", "f-orphan")
    # Recovery holds no send call: settling came from chain state only.
    assert recovered.latest_ref("f-yes") == "sig-yes"
    assert recovered.is_settled("f-yes") is True


def test_mark_unknown_needs_a_ref(tmp_path: Path) -> None:
    store = SignedStore(tmp_path / "rows.jsonl")
    store.record_signed("f-x", b"bytes-x")
    with pytest.raises(ValueError):
        store.mark_unknown("f-x", "")
