"""LIV-12, criterion 15: shadow-live records the gap, never sends."""

from __future__ import annotations

from pathlib import Path

import pytest

from pumpgrok.execution.live import shadow as shadow_module
from pumpgrok.execution.live.shadow import (
    IntendedFrame,
    ShadowRecorder,
    ShadowSendRefused,
)

_MODULE = Path(shadow_module.__file__)

_STRUCTURALLY_ABSENT = (
    "SignerClient",
    "signer_client",
    "send_frame",
    "IpcTransport",
)


def _frame(**overrides) -> IntendedFrame:
    base: dict = {
        "ticket_id": "ticket-1",
        "side": "buy",
        "mint": "mint-1",
        "amount_lamports": 1_000,
        "expected_fill_lamports": 990,
        "simulated_fill_lamports": 975,
    }
    base.update(overrides)
    return IntendedFrame(**base)


def test_records_intended_frame_with_expected_vs_simulated_gap() -> None:
    recorder = ShadowRecorder()
    gap = recorder.record(_frame())
    assert gap.ticket_id == "ticket-1"
    assert gap.expected_fill_lamports == 990
    assert gap.simulated_fill_lamports == 975
    assert gap.gap_lamports == -15
    assert gap.expected_basis == "quote"
    assert gap.simulated_basis == "simulate"
    assert recorder.frames == (_frame(),)


def test_zero_send_frames_emitted() -> None:
    recorder = ShadowRecorder()
    recorder.record(_frame(ticket_id="a"))
    recorder.record(_frame(ticket_id="b"))
    assert recorder.sent_count == 0
    assert len(recorder.frames) == 2
    assert not hasattr(recorder, "transport")
    assert not hasattr(recorder, "send")


def test_forced_send_is_refused_and_journaled() -> None:
    recorder = ShadowRecorder()
    recorder.record(_frame())
    with pytest.raises(ShadowSendRefused):
        recorder.attempted_send("ticket-1")
    assert recorder.sent_count == 0
    assert recorder.journal == (
        {"event": "shadow_send_refused", "ticket_id": "ticket-1"},
    )


def test_invalid_frames_refused() -> None:
    recorder = ShadowRecorder()
    with pytest.raises(ShadowSendRefused):
        recorder.record(None)
    with pytest.raises(ShadowSendRefused):
        recorder.record(_frame(ticket_id=""))
    with pytest.raises(ShadowSendRefused):
        recorder.record(_frame(amount_lamports=0))
    assert recorder.frames == ()


def test_no_signer_reference_on_shadow_path() -> None:
    text = _MODULE.read_text(encoding="utf-8")
    for token in _STRUCTURALLY_ABSENT:
        assert token not in text, token
