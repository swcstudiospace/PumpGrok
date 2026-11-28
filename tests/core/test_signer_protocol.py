"""LIV-09, criterion 12 (protocol half): the desk-side signer contract names
the single-send order as types only, with no send path and no signing imports."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from pumpgrok.core.signer_protocol import (
    MAX_SEND_RETRIES,
    RETRY_ON_UNKNOWN,
    SEND_ORDER,
    SendOutcome,
    SendRequest,
    SendResult,
    SignerProtocol,
    may_retry,
)

_REPO = Path(__file__).resolve().parents[2]
_NEW_FILES = (
    _REPO / "src" / "pumpgrok" / "ledger" / "stop_state.py",
    _REPO / "src" / "pumpgrok" / "core" / "signer_protocol.py",
)
_FORBIDDEN = ("solders", "solana", "sendTransaction", "Keypair")


def test_single_send_constants() -> None:
    assert MAX_SEND_RETRIES == 0
    assert RETRY_ON_UNKNOWN is False
    assert SEND_ORDER == ("signed_row_fsync", "send")
    assert SEND_ORDER.index("signed_row_fsync") < SEND_ORDER.index("send")


def test_unknown_is_never_retried() -> None:
    for outcome in (SendOutcome.CONFIRMED, SendOutcome.FAILED, SendOutcome.UNKNOWN):
        for attempt in (0, 1, 2):
            assert may_retry(outcome, attempt) is False
    assert may_retry("unknown", 0) is False
    assert may_retry("failed", 0) is False


def test_stub_implements_the_protocol() -> None:
    class StubSigner(SignerProtocol):
        @property
        def max_retries(self) -> int:
            return MAX_SEND_RETRIES

        def submit(self, request: SendRequest) -> SendResult:
            assert request.signed_row_id
            return SendResult(outcome=SendOutcome.UNKNOWN)

    stub = StubSigner()
    assert stub.max_retries == 0
    result = stub.submit(SendRequest(signed_row_id="signed-row-1"))
    assert result.outcome is SendOutcome.UNKNOWN
    assert result.attempts == 1
    assert may_retry(result.outcome, result.attempts) is False


def test_request_and_result_are_frozen_value_types() -> None:
    request = SendRequest(signed_row_id="signed-row-1")
    with pytest.raises(FrozenInstanceError):
        request.signed_row_id = "other"  # type: ignore[misc]
    result = SendResult(outcome=SendOutcome.CONFIRMED)
    with pytest.raises(FrozenInstanceError):
        result.attempts = 2  # type: ignore[misc]


def test_new_files_introduce_no_signing_symbols() -> None:
    for path in _NEW_FILES:
        text = path.read_text(encoding="utf-8")
        for symbol in _FORBIDDEN:
            assert symbol not in text, f"{path.name} introduces {symbol!r}"
