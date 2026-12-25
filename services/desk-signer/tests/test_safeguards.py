"""Destination allowlist, daily cap, per-message failure isolation and operator reconcile."""

from __future__ import annotations

import json
import socket
import struct
import threading
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from desk_signer.__main__ import main
from desk_signer.nonce import NonceWindow
from desk_signer.policy import FixedBlockhashSource, Frame, Instruction, Policy
from desk_signer.server import SignerServer
from desk_signer.store import SignedStore
from pumpgrok.core.signer_protocol import SendOutcome

BLOCKHASH = "BH-9"


def _policy(**overrides: Any) -> Policy:
    settings: dict[str, Any] = {
        "wallet_atas": frozenset(),
        "destinations": frozenset({"DST"}),
        "blockhash": FixedBlockhashSource(BLOCKHASH),
    }
    return Policy(**(settings | overrides))


def _frame(frame_id: str, nonce: int, *, destination: str = "DST", amount: int = 600) -> Frame:
    frame = Frame(
        frame_id=frame_id,
        nonce=nonce,
        instructions=(
            Instruction(
                program="system",
                name="transfer",
                source="SRC",
                destination=destination,
                amount_lamports=amount,
            ),
        ),
    )
    return replace(frame, final_bytes=_policy().canonical_bytes(frame, blockhash=BLOCKHASH))


def _server(tmp_path: Path, policy: Policy) -> SignerServer:
    return SignerServer(
        "127.0.0.1",
        0,
        attest_key=bytes(32),
        policy=policy,
        nonces=NonceWindow(tmp_path / "state" / "nonce.mark"),
        store=SignedStore(tmp_path / "state" / "rows.jsonl"),
        send=lambda approved: (SendOutcome.CONFIRMED, "sig-1"),
        today=lambda: "2030-01-01",
    )


def _exchange(sock: socket.socket, payload: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps(payload).encode()
    sock.sendall(struct.pack("!I", len(body)) + body)
    with sock.makefile("rb") as stream:
        (length,) = struct.unpack("!I", stream.read(4))
        reply: dict[str, Any] = json.loads(stream.read(length))
    return reply


def _submit(server: SignerServer, frame: Frame) -> dict[str, Any]:
    client, peer = socket.socketpair()
    client.settimeout(5)
    peer.settimeout(5)

    def _serve() -> None:
        with peer:
            server.serve_connection(peer)

    worker = threading.Thread(target=_serve, daemon=True)
    worker.start()
    with client:
        nonce = _exchange(client, {"type": "hello"})["nonce"]
        reply = _exchange(client, {"type": "submit", "nonce": nonce, "frame": frame.to_mapping()})
    worker.join(timeout=5)
    assert not worker.is_alive()
    return reply


def test_unlisted_destination_is_refused() -> None:
    decision = _policy().evaluate(_frame("f-1", 1, destination="ELSEWHERE"))
    assert decision.step == "deny_destination"


def test_daily_cap_holds_across_a_restart(tmp_path: Path) -> None:
    policy = _policy(max_daily_lamports=1000)
    assert _submit(_server(tmp_path, policy), _frame("f-1", 1))["type"] == "result"
    refused = _submit(_server(tmp_path, policy), _frame("f-2", 2))
    assert refused["step"] == "deny_daily_cap"


def test_a_failing_message_is_refused_and_later_ones_are_served(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = _server(tmp_path, _policy())

    def _broken(nonce: int) -> int:
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(server._nonces, "accept", _broken)
        assert _submit(server, _frame("f-1", 1))["type"] == "refused"
    assert _submit(server, _frame("f-2", 2))["outcome"] == SendOutcome.CONFIRMED.value


def test_operator_reconcile_settles_from_supplied_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DESK_SIGNER_DATA_DIR", str(tmp_path))
    store = SignedStore(tmp_path / "signed-rows.jsonl")
    store.record_signed("f-1", b"one")
    store.record_signed("f-2", b"two")

    assert main(["reconcile", "--ref", "f-1=sig-1", "--confirmed", "sig-1"]) == 0
    assert SignedStore(tmp_path / "signed-rows.jsonl").pending_frames() == ("f-2",)

    assert main(["reconcile", "--ref", "nope=sig-2"]) == 1
    capsys.readouterr()
    assert main(["pending"]) == 0
    assert capsys.readouterr().out == "f-2\tref=\n"
