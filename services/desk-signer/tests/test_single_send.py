"""LIV-09, signer side: one SIGNED row buys at most one send, UNKNOWN never retries."""

from __future__ import annotations

from pathlib import Path

import pytest

from desk_signer.reconcile import recover
from desk_signer.store import FrameAlreadySettled, SignedStore
from pumpgrok.core.signer_protocol import SendOutcome, may_retry


class _SilentChain:
    """Chain that knows no ref: recovery must settle nothing and send nothing."""

    def status_of(self, ref: str) -> SendOutcome | None:
        _ = ref
        return None


def test_crash_between_fsync_and_send_sends_at_most_once(tmp_path: Path) -> None:
    """A crash after the SIGNED fsync recovers without an automatic resend."""
    path = tmp_path / "rows.jsonl"
    calls: list[bytes] = []

    def _send(approved: bytes) -> tuple[SendOutcome, str]:
        calls.append(approved)
        return (SendOutcome.CONFIRMED, "sig-1")

    store = SignedStore(path)
    store.record_signed("f-crash", b"approved-bytes")
    del store  # the crash: SIGNED is fsynced, no terminal row exists

    recovered = SignedStore(path)
    assert recovered.pending_frames() == ("f-crash",)
    assert recovered.latest_ref("f-crash") == ""
    report = recover(recovered, _SilentChain())
    assert report.still_pending == ("f-crash",)
    assert calls == []
    with pytest.raises(FrameAlreadySettled):
        recovered.attempt("f-crash", b"approved-bytes", _send)
    assert calls == []


def test_unknown_outcome_performs_no_second_attempt(tmp_path: Path) -> None:
    calls: list[bytes] = []

    def _unknown(approved: bytes) -> tuple[SendOutcome, str]:
        calls.append(approved)
        return (SendOutcome.UNKNOWN, "")

    store = SignedStore(tmp_path / "rows.jsonl")
    result = store.attempt("f-unknown", b"approved-bytes", _unknown)
    assert result.outcome is SendOutcome.UNKNOWN
    assert result.attempts == 1
    assert may_retry(result.outcome, result.attempts) is False
    assert len(calls) == 1
    with pytest.raises(FrameAlreadySettled):
        store.attempt("f-unknown", b"approved-bytes", _unknown)
    assert len(calls) == 1


def test_duplicate_frame_id_after_completed_send_is_deduped(tmp_path: Path) -> None:
    calls: list[bytes] = []

    def _send(approved: bytes) -> tuple[SendOutcome, str]:
        calls.append(approved)
        return (SendOutcome.CONFIRMED, "sig-1")

    store = SignedStore(tmp_path / "rows.jsonl")
    first = store.attempt("f-dup", b"approved-bytes", _send)
    assert first.outcome is SendOutcome.CONFIRMED
    assert store.is_settled("f-dup") is True
    with pytest.raises(FrameAlreadySettled):
        store.attempt("f-dup", b"approved-bytes", _send)
    assert len(calls) == 1
