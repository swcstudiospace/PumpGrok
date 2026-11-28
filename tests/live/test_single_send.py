"""LIV-09 desk side, criterion 12 desk side: SIGNED fsync first, single send."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from pumpgrok.core.signer_protocol import (
    MAX_SEND_RETRIES,
    SEND_ORDER,
    SendOutcome,
    SendRequest,
    may_retry,
)
from pumpgrok.execution.live.signer_client import (
    FinalBytesMismatchError,
    FsyncFileSink,
    Instruction,
    IpcResponse,
    PolicyRefusalError,
    SignedRowMismatchError,
    SignerClient,
    SignerFrame,
    Token2022Destination,
)


class FakeTransport:
    """IPC sink recording call order against a shared event log."""

    def __init__(self, events: list, response: IpcResponse) -> None:
        self._events = events
        self._response = response
        self.calls = 0

    def send_frame(self, frame: SignerFrame) -> IpcResponse:
        self.calls += 1
        self._events.append(("send", frame.signed_row_id))
        return self._response


class FakeSink:
    """SIGNED-row sink recording persist order against a shared event log."""

    def __init__(self, events: list) -> None:
        self._events = events

    def persist_signed(self, row_id: str, payload: Mapping[str, Any]) -> None:
        self._events.append(("persist", row_id))


def _frame(**overrides: Any) -> SignerFrame:
    base: dict[str, Any] = {
        "signed_row_id": "row-1",
        "instructions": (Instruction(program="system", name="transfer"),),
        "transaction_b64": "approved-bytes",
        "blockhash_slot": "slot-9",
        "blockhash_source": "signer",
    }
    base.update(overrides)
    return SignerFrame(**base)


def _client(events: list, outcome: SendOutcome = SendOutcome.UNKNOWN) -> FakeTransport:
    response = IpcResponse(outcome=outcome, signed_bytes="approved-bytes", ref="ref-1")
    transport = FakeTransport(events, response)
    return transport


def test_signed_row_fsynced_before_send_frame() -> None:
    events: list = []
    transport = _client(events, SendOutcome.CONFIRMED)
    client = SignerClient(transport=transport, sink=FakeSink(events))
    result = client.submit(SendRequest(signed_row_id="row-1"), _frame())
    assert result.outcome is SendOutcome.CONFIRMED
    assert result.attempts == 1
    assert events == [("persist", "row-1"), ("send", "row-1")]
    assert SEND_ORDER.index("signed_row_fsync") < SEND_ORDER.index("send")


def test_max_retries_is_zero_and_unknown_never_retried() -> None:
    assert MAX_SEND_RETRIES == 0
    events: list = []
    transport = _client(events, SendOutcome.UNKNOWN)
    client = SignerClient(transport=transport, sink=FakeSink(events))
    assert client.max_retries == 0
    result = client.submit(SendRequest(signed_row_id="row-1"), _frame())
    assert result.outcome is SendOutcome.UNKNOWN
    assert transport.calls == 1
    assert may_retry(result.outcome, result.attempts) is False


def test_non_allowlisted_frame_refused_before_ipc() -> None:
    events: list = []
    transport = _client(events)
    client = SignerClient(transport=transport, sink=FakeSink(events))
    frame = _frame(instructions=(Instruction(program="evil-program", name="drain"),))
    with pytest.raises(PolicyRefusalError) as excinfo:
        client.submit(SendRequest(signed_row_id="row-1"), frame)
    assert excinfo.value.fields.get("rule") == "allowlist"
    assert transport.calls == 0
    assert events == []


def test_alt_table_present_refused_before_ipc() -> None:
    events: list = []
    transport = _client(events)
    client = SignerClient(transport=transport, sink=FakeSink(events))
    frame = _frame(address_lookup_tables=("alt-table-1",))
    with pytest.raises(PolicyRefusalError) as excinfo:
        client.submit(SendRequest(signed_row_id="row-1"), frame)
    assert excinfo.value.fields.get("rule") == "alt-refused"
    assert transport.calls == 0


def test_token2022_shape_refused() -> None:
    events: list = []
    transport = _client(events)
    client = SignerClient(transport=transport, sink=FakeSink(events))
    frame = _frame(token2022_destinations=(Token2022Destination(wallet="w", ata=""),))
    with pytest.raises(PolicyRefusalError) as excinfo:
        client.submit(SendRequest(signed_row_id="row-1"), frame)
    assert excinfo.value.fields.get("rule") == "token2022-wallet-ata"
    assert transport.calls == 0


def test_foreign_blockhash_refused() -> None:
    events: list = []
    transport = _client(events)
    client = SignerClient(transport=transport, sink=FakeSink(events))
    frame = _frame(blockhash_source="desk")
    with pytest.raises(PolicyRefusalError) as excinfo:
        client.submit(SendRequest(signed_row_id="row-1"), frame)
    assert excinfo.value.fields.get("rule") == "signer-owned-blockhash"
    assert transport.calls == 0


def test_mutated_final_bytes_refused() -> None:
    events: list = []
    response = IpcResponse(outcome=SendOutcome.CONFIRMED, signed_bytes="mutated", ref="r")
    transport = FakeTransport(events, response)
    client = SignerClient(transport=transport, sink=FakeSink(events))
    with pytest.raises(FinalBytesMismatchError) as excinfo:
        client.submit(SendRequest(signed_row_id="row-1"), _frame())
    assert excinfo.value.fields.get("rule") == "final-bytes"


def test_row_mismatch_refused_before_persist() -> None:
    events: list = []
    transport = _client(events)
    client = SignerClient(transport=transport, sink=FakeSink(events))
    with pytest.raises(SignedRowMismatchError):
        client.submit(SendRequest(signed_row_id="row-2"), _frame())
    assert events == []


def test_fsync_file_sink_writes_before_send(tmp_path) -> None:
    events: list = []
    transport = _client(events, SendOutcome.CONFIRMED)
    sink = FsyncFileSink(tmp_path / "signed")
    client = SignerClient(transport=transport, sink=sink)
    client.submit(SendRequest(signed_row_id="row-9"), _frame(signed_row_id="row-9"))
    stored = tmp_path / "signed" / "row-9.json"
    assert stored.is_file()
    assert events == [("send", "row-9")]
