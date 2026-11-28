"""LIV-09, desk side: the SIGNED row is fsynced before the send, once, never retried."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import socket
import struct
import threading
from collections.abc import Mapping
from typing import Any

import pytest

from pumpgrok.core.signer_protocol import (
    MAX_SEND_RETRIES,
    SendOutcome,
    SendRequest,
    may_retry,
)
from pumpgrok.execution.live.signer_client import (
    DeskSignerClient,
    SignerAttestationError,
    SignerConfigError,
    SignerEndpoint,
    SignerRefused,
    submit_signed,
)

ATTEST_KEY = bytes(32)
WRONG_KEY = b"\x02" * 32
POLICY_DIGEST = "digest-for-tests"
TX_B64 = base64.b64encode(b"tx-bytes-for-tests").decode("ascii")


def _describe_allowlisted(request: Any) -> tuple[Mapping[str, Any], ...]:
    _ = request
    return (
        {
            "program": "system",
            "name": "transfer",
            "source": "SRC",
            "destination": "DST",
            "amount_lamports": 500,
        },
    )


def _send_msg(sock: socket.socket, payload: dict[str, Any]) -> None:
    body = json.dumps(payload).encode()
    sock.sendall(struct.pack("!I", len(body)) + body)


def _recv_exact(sock: socket.socket, count: int) -> bytes:
    chunks: list[bytes] = []
    remaining = count
    while remaining > 0:
        chunk = sock.recv(remaining)
        if not chunk:
            raise ConnectionError("peer closed mid-message")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _recv_msg(sock: socket.socket) -> dict[str, Any]:
    (length,) = struct.unpack("!I", _recv_exact(sock, 4))
    raw = json.loads(_recv_exact(sock, length).decode("utf-8"))
    assert isinstance(raw, dict)
    return raw


class _FakeSigner:
    """Minimal wire-level signer: attests, records submits, answers scripted outcomes."""

    def __init__(
        self,
        *,
        outcome: str = "confirmed",
        ref: str = "sig-test",
        refuse: str | None = None,
    ) -> None:
        self.outcome = outcome
        self.ref = ref
        self.refuse = refuse
        self.submits: list[dict[str, Any]] = []
        self.hellos = 0
        self.connections = 0
        self.events: list[str] = []
        self._stopping = threading.Event()
        self._listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._listener.bind(("127.0.0.1", 0))
        self._listener.listen(1)
        self._listener.settimeout(0.2)
        self.port: int = int(self._listener.getsockname()[1])
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def start(self) -> _FakeSigner:
        """Begin accepting loopback connections in the background."""
        self._thread.start()
        return self

    def stop(self) -> None:
        """Stop the listener and wait for the accept loop to exit."""
        self._stopping.set()
        self._listener.close()
        self._thread.join(timeout=5)

    def _serve(self) -> None:
        while not self._stopping.is_set():
            try:
                conn, _peer = self._listener.accept()
            except OSError:
                break
            with conn:
                conn.settimeout(5)
                self.connections += 1
                self._handle(conn)

    def _attestation(self, nonce: str) -> dict[str, Any]:
        material = f"{POLICY_DIGEST}.{nonce}".encode()
        mac = hmac.new(ATTEST_KEY, material, hashlib.sha256).hexdigest()
        return {
            "type": "attestation",
            "policy_digest": POLICY_DIGEST,
            "nonce": nonce,
            "mac": mac,
        }

    def _handle(self, conn: socket.socket) -> None:
        try:
            first = _recv_msg(conn)
        except ConnectionError:
            return
        if first.get("type") != "hello":
            return
        self.hellos += 1
        nonce = "nonce-for-tests"
        try:
            _send_msg(conn, self._attestation(nonce))
            second = _recv_msg(conn)
        except ConnectionError:
            return
        if second.get("type") != "submit" or second.get("nonce") != nonce:
            return
        self.events.append("frame")
        frame = second.get("frame", {})
        self.submits.append(frame if isinstance(frame, dict) else {})
        if self.refuse is not None:
            _send_msg(conn, {"type": "refused", "reason": self.refuse})
        else:
            _send_msg(
                conn, {"type": "result", "outcome": self.outcome, "ref": self.ref, "attempts": 1}
            )

    def client(self, **overrides: Any) -> DeskSignerClient:
        """One desk client wired to this fake with the shared test key."""
        args: dict[str, Any] = {
            "attest_key": ATTEST_KEY,
            "policy_digest": POLICY_DIGEST,
            "describe_instructions": _describe_allowlisted,
        }
        args.update(overrides)
        return DeskSignerClient(SignerEndpoint(port=self.port), **args)


def _request(row_id: str = "signed-row-1") -> SendRequest:
    return SendRequest(signed_row_id=row_id, transaction_b64=TX_B64)


def test_fsync_runs_before_the_send_call() -> None:
    signer = _FakeSigner().start()
    try:
        events: list[str] = signer.events
        client = signer.client()
        result = submit_signed(
            fsync_row=lambda: events.append("fsync"),
            client=client,
            request=_request(),
        )
    finally:
        signer.stop()
    assert result.outcome is SendOutcome.CONFIRMED
    assert events == ["fsync", "frame"]


def test_exactly_one_frame_per_row() -> None:
    signer = _FakeSigner().start()
    try:
        result = submit_signed(fsync_row=lambda: None, client=signer.client(), request=_request())
    finally:
        signer.stop()
    assert len(signer.submits) == 1
    assert result.attempts == 1
    assert result.ref == "sig-test"


def test_max_retries_is_zero() -> None:
    signer = _FakeSigner().start()
    try:
        client = signer.client()
    finally:
        signer.stop()
    assert client.max_retries == 0
    assert MAX_SEND_RETRIES == 0


@pytest.mark.parametrize("outcome", ["confirmed", "failed", "unknown"])
def test_terminal_outcomes_are_never_retried(outcome: str) -> None:
    signer = _FakeSigner(outcome=outcome).start()
    try:
        result = submit_signed(fsync_row=lambda: None, client=signer.client(), request=_request())
    finally:
        signer.stop()
    assert result.outcome is SendOutcome(outcome)
    assert result.attempts == 1
    assert len(signer.submits) == 1
    assert may_retry(result.outcome, result.attempts) is False


def test_attestation_mismatch_sends_nothing() -> None:
    signer = _FakeSigner().start()
    try:
        client = signer.client(attest_key=WRONG_KEY)
        with pytest.raises(SignerAttestationError):
            submit_signed(fsync_row=lambda: None, client=client, request=_request())
    finally:
        signer.stop()
    assert signer.hellos == 1
    assert signer.submits == []


def test_refused_reply_raises_without_retry() -> None:
    signer = _FakeSigner(refuse="policy says no").start()
    try:
        with pytest.raises(SignerRefused):
            submit_signed(fsync_row=lambda: None, client=signer.client(), request=_request())
    finally:
        signer.stop()
    assert len(signer.submits) == 1


def test_empty_row_id_never_connects() -> None:
    signer = _FakeSigner().start()
    try:
        with pytest.raises(ValueError):
            submit_signed(
                fsync_row=lambda: None,
                client=signer.client(),
                request=SendRequest(signed_row_id="", transaction_b64=TX_B64),
            )
    finally:
        signer.stop()
    assert signer.connections == 0


def test_non_loopback_endpoint_is_refused() -> None:
    with pytest.raises(SignerConfigError):
        DeskSignerClient(
            SignerEndpoint(host="192.0.2.1"),
            attest_key=ATTEST_KEY,
            policy_digest=POLICY_DIGEST,
        )


def test_bad_transaction_bytes_are_refused() -> None:
    signer = _FakeSigner().start()
    try:
        with pytest.raises(ValueError):
            submit_signed(
                fsync_row=lambda: None,
                client=signer.client(),
                request=SendRequest(signed_row_id="row-1", transaction_b64="!!!"),
            )
    finally:
        signer.stop()
    assert signer.connections == 0
