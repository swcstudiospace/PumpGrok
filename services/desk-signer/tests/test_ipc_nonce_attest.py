"""LIV-08: loopback IPC, the nonce window, and socket attestation."""

from __future__ import annotations

import json
import socket
import struct
import threading
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from desk_signer.attest import Attestation, AttestationError
from desk_signer.nonce import NonceRejected, NonceWindow
from desk_signer.policy import (
    FixedBlockhashSource,
    Frame,
    Instruction,
    Policy,
)
from desk_signer.server import SignerConfigError, SignerServer
from desk_signer.store import SignedStore
from pumpgrok.core.signer_protocol import SendOutcome

BLOCKHASH = "BH-9"
ATTEST_KEY = bytes(32)


def _policy(atas: frozenset[str] = frozenset({"ATA-1"})) -> Policy:
    return Policy(
        wallet_atas=atas,
        destinations=frozenset({"DST"}),
        blockhash=FixedBlockhashSource(BLOCKHASH),
    )


def _server(
    tmp_path: Path,
    *,
    send_calls: list[bytes] | None = None,
    window: int = 1024,
    host: str = "127.0.0.1",
) -> SignerServer:
    def _send(approved: bytes) -> tuple[SendOutcome, str]:
        if send_calls is not None:
            send_calls.append(approved)
        return (SendOutcome.CONFIRMED, "sig-1")

    return SignerServer(
        host,
        0,
        attest_key=ATTEST_KEY,
        policy=_policy(),
        nonces=NonceWindow(tmp_path / "nonce.mark", window=window),
        store=SignedStore(tmp_path / "rows.jsonl"),
        send=_send,
    )


def _approved_frame(frame_id: str, nonce: int) -> Frame:
    policy = _policy()
    frame = Frame(
        frame_id=frame_id,
        nonce=nonce,
        instructions=(
            Instruction(
                program="system",
                name="transfer",
                source="SRC",
                destination="DST",
                amount_lamports=500,
            ),
        ),
    )
    return replace(frame, final_bytes=policy.canonical_bytes(frame, blockhash=BLOCKHASH))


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


def _connected_pair(server: SignerServer) -> tuple[socket.socket, threading.Thread]:
    client, peer = socket.socketpair()
    client.settimeout(5)
    peer.settimeout(5)
    worker = threading.Thread(target=server.serve_connection, args=(peer,), daemon=True)
    worker.start()
    return client, worker


def _handshake_nonce(client: socket.socket) -> str:
    _send_msg(client, {"type": "hello"})
    reply = _recv_msg(client)
    assert reply["type"] == "attestation"
    assert isinstance(reply["nonce"], str) and reply["nonce"]
    return reply["nonce"]


def test_non_loopback_bind_is_refused(tmp_path: Path) -> None:
    with pytest.raises(SignerConfigError):
        _server(tmp_path, host="192.0.2.1")


def test_loopback_bind_works(tmp_path: Path) -> None:
    server = _server(tmp_path)
    port = server.bind()
    try:
        assert port > 0
    finally:
        server.close()


def test_reused_nonce_is_refused(tmp_path: Path) -> None:
    window = NonceWindow(tmp_path / "nonce.mark")
    assert window.accept(1) == 1
    with pytest.raises(NonceRejected):
        window.accept(1)


def test_out_of_window_nonce_is_refused(tmp_path: Path) -> None:
    window = NonceWindow(tmp_path / "nonce.mark", window=4)
    window.accept(1)
    with pytest.raises(NonceRejected):
        window.accept(6)


def test_restart_keeps_the_high_water_mark(tmp_path: Path) -> None:
    mark = tmp_path / "nonce.mark"
    first = NonceWindow(mark)
    accepted = first.accept(3)
    second = NonceWindow(mark)
    assert second.high_water == accepted
    with pytest.raises(NonceRejected):
        second.accept(accepted)
    assert second.accept(accepted + 1) == accepted + 1


def test_health_probe_answers_without_auth(tmp_path: Path) -> None:
    server = _server(tmp_path)
    client, worker = _connected_pair(server)
    try:
        _send_msg(client, {"type": "health"})
        reply = _recv_msg(client)
    finally:
        client.close()
        worker.join(timeout=5)
    assert reply == {"ok": True, "service": "desk-signer"}
    assert not worker.is_alive()


def test_submit_without_handshake_is_refused(tmp_path: Path) -> None:
    server = _server(tmp_path)
    client, worker = _connected_pair(server)
    try:
        _send_msg(client, {"type": "submit", "nonce": "none", "frame": {}})
        reply = _recv_msg(client)
    finally:
        client.close()
        worker.join(timeout=5)
    assert reply["type"] == "refused"


def test_wrong_handshake_nonce_blocks_frames(tmp_path: Path) -> None:
    server = _server(tmp_path)
    client, worker = _connected_pair(server)
    try:
        assert _handshake_nonce(client)
        frame = _approved_frame("f-1", 1)
        _send_msg(client, {"type": "submit", "nonce": "wrong", "frame": frame.to_mapping()})
        reply = _recv_msg(client)
    finally:
        client.close()
        worker.join(timeout=5)
    assert reply["type"] == "refused"
    assert "attestation" in str(reply.get("reason", ""))


def test_malformed_attestation_shape_is_rejected() -> None:
    with pytest.raises(AttestationError):
        Attestation.from_mapping({"type": "attestation"})


def test_duplicate_frame_id_sends_once(tmp_path: Path) -> None:
    calls: list[bytes] = []
    server = _server(tmp_path, send_calls=calls)
    client, worker = _connected_pair(server)
    try:
        first = _handshake_nonce(client)
        _send_msg(
            client,
            {"type": "submit", "nonce": first, "frame": _approved_frame("f-9", 1).to_mapping()},
        )
        result = _recv_msg(client)
        assert result["type"] == "result"
        second = _handshake_nonce(client)
        _send_msg(
            client,
            {"type": "submit", "nonce": second, "frame": _approved_frame("f-9", 2).to_mapping()},
        )
        refused = _recv_msg(client)
    finally:
        client.close()
        worker.join(timeout=5)
    assert refused["type"] == "refused"
    assert len(calls) == 1
