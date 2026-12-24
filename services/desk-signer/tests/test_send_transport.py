"""SPE-41351: the send transport is injectable; the default still refuses.

All transports here are fakes: no network, no RPC endpoint, no keys.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from desk_signer.nonce import NonceWindow
from desk_signer.policy import FixedBlockhashSource, Frame, Instruction, Policy
from desk_signer.server import SignerConfigError, SignerServer
from desk_signer.store import SignedStore
from desk_signer.transport import (
    CallableTransport,
    RefusingTransport,
    SendTransport,
    TransportNotWiredError,
    as_send_fn,
    default_transport,
)
from pumpgrok.core.signer_protocol import SendOutcome

BLOCKHASH = "BH-9"
ATTEST_KEY = bytes(32)


class FakeTransport:
    """In-memory transport: records the approved bytes, returns a canned result."""

    def __init__(self, outcome: SendOutcome = SendOutcome.CONFIRMED, ref: str = "sig-fake") -> None:
        self.calls: list[bytes] = []
        self._outcome = outcome
        self._ref = ref

    def send(self, approved: bytes) -> tuple[SendOutcome, str]:
        self.calls.append(approved)
        return (self._outcome, self._ref)


def _policy() -> Policy:
    return Policy(
        wallet_atas=frozenset({"ATA-1"}),
        destinations=frozenset({"DST"}),
        blockhash=FixedBlockhashSource(BLOCKHASH),
    )


def test_fake_transport_satisfies_the_protocol() -> None:
    transport: SendTransport = FakeTransport()
    outcome, ref = transport.send(b"approved")
    assert outcome is SendOutcome.CONFIRMED
    assert ref == "sig-fake"


def test_default_transport_is_the_refusing_one() -> None:
    transport = default_transport()
    assert isinstance(transport, RefusingTransport)
    with pytest.raises(TransportNotWiredError, match="no send transport is wired"):
        transport.send(b"approved-bytes")


def test_callable_transport_and_as_send_fn_adapt_plain_callables() -> None:
    seen: list[bytes] = []

    def _fn(approved: bytes) -> tuple[SendOutcome, str]:
        seen.append(approved)
        return (SendOutcome.FAILED, "sig-x")

    transport = CallableTransport(_fn)
    assert transport.send(b"a") == (SendOutcome.FAILED, "sig-x")
    assert as_send_fn(transport)(b"b") == (SendOutcome.FAILED, "sig-x")
    assert seen == [b"a", b"b"]


def _server(tmp_path: Path, transport: SendTransport) -> SignerServer:
    return SignerServer(
        "127.0.0.1",
        0,
        attest_key=ATTEST_KEY,
        policy=_policy(),
        nonces=NonceWindow(tmp_path / "nonce.mark"),
        store=SignedStore(tmp_path / "rows.jsonl"),
        transport=transport,
    )


def test_server_rejects_send_and_transport_together(tmp_path: Path) -> None:
    with pytest.raises(SignerConfigError, match="not both"):
        SignerServer(
            "127.0.0.1",
            0,
            attest_key=ATTEST_KEY,
            policy=_policy(),
            nonces=NonceWindow(tmp_path / "nonce.mark"),
            store=SignedStore(tmp_path / "rows.jsonl"),
            send=lambda approved: (SendOutcome.CONFIRMED, "sig-1"),
            transport=FakeTransport(),
        )


def test_server_requires_a_send_path(tmp_path: Path) -> None:
    with pytest.raises(SignerConfigError, match="is required"):
        SignerServer(
            "127.0.0.1",
            0,
            attest_key=ATTEST_KEY,
            policy=_policy(),
            nonces=NonceWindow(tmp_path / "nonce.mark"),
            store=SignedStore(tmp_path / "rows.jsonl"),
        )


def test_store_attempt_runs_exactly_once_through_a_fake_transport(tmp_path: Path) -> None:
    fake = FakeTransport()
    store = SignedStore(tmp_path / "rows.jsonl")
    result = store.attempt("f-1", b"approved-bytes", as_send_fn(fake))
    assert result.outcome is SendOutcome.CONFIRMED
    assert result.attempts == 1
    assert fake.calls == [b"approved-bytes"]
    assert store.is_settled("f-1") is True


def test_refusing_transport_settles_unknown_and_never_fakes_success(tmp_path: Path) -> None:
    store = SignedStore(tmp_path / "rows.jsonl")
    result = store.attempt("f-2", b"approved-bytes", as_send_fn(default_transport()))
    assert result.outcome is SendOutcome.UNKNOWN
    assert result.ref == ""
    assert store.is_settled("f-2") is True


def test_approved_frame_flows_through_server_with_fake_transport(tmp_path: Path) -> None:
    """End to end over the checked-frame path helper: policy -> store -> fake."""
    fake = FakeTransport()
    server = _server(tmp_path, fake)
    policy = _policy()
    lamports = 500
    frame = Frame(
        frame_id="f-3",
        nonce=1,
        instructions=(
            Instruction(
                program="system",
                name="transfer",
                source="SRC",
                destination="DST",
                amount_lamports=lamports,
            ),
        ),
    )
    frame = replace(frame, final_bytes=policy.canonical_bytes(frame, blockhash=BLOCKHASH))
    checked, approved, spend = server._checked_frame(
        {"nonce": "n-1", "frame": frame.to_mapping()}, handshake="n-1"
    )
    assert checked.frame_id == "f-3"
    assert spend.lamports == lamports
    result = server._store.attempt(checked.frame_id, approved, fake.send, spend)
    assert result.outcome is SendOutcome.CONFIRMED
    assert fake.calls == [approved]
