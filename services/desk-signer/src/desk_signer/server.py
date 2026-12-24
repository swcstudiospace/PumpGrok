"""Loopback IPC endpoint: one frame at a time, attested, policy-checked (LIV-08).

Wire framing is a 4-byte big-endian length prefix plus JSON, capped at 1 MiB.
Message types, desk to signer:

- ``{"type": "health"}`` answers ``{"ok": true, "service": "desk-signer"}``
  without authentication, like the gateway ``/healthz`` precedent;
- ``{"type": "hello"}`` answers the socket attestation for this connection;
- ``{"type": "submit", "nonce": ..., "frame": {...}}`` runs one frame through
  the nonce window, the instruction policy, the durable SIGNED row, and the
  single send call, answering ``result`` or ``refused``.

Connections are served sequentially: one frame at a time, never concurrently.
A failure while handling one message is answered ``refused`` and closes that
connection only; the listener keeps serving.
A submit on a connection that never completed the handshake is refused, and
the listener binds loopback only (any other host is refused before bind).
"""

from __future__ import annotations

import json
import logging
import socket
import struct
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any, Final

from desk_signer.attest import Attestation, build_attestation, fresh_nonce
from desk_signer.nonce import NonceRejected, NonceWindow
from desk_signer.policy import Frame, FrameRejected, Policy, allowlist_digest
from desk_signer.store import FrameAlreadySettled, SignedStore, Spend
from desk_signer.transport import SendTransport
from pumpgrok.core.errors import PumpgrokError
from pumpgrok.core.signer_protocol import SEND_ORDER, SendOutcome, SendResult

_LOG = logging.getLogger(__name__)

#: Hosts considered loopback for the bind refusal (gateway precedent).
LOOPBACK_HOSTS: Final[frozenset[str]] = frozenset({"127.0.0.1", "localhost", "::1"})

#: Largest accepted framing payload (gateway body-cap precedent: 1 MiB).
MAX_MESSAGE_BYTES: Final[int] = 1_048_576

#: Length prefix: one unsigned 32-bit big-endian integer.
PREFIX = struct.Struct("!I")

#: Service name reported by the unauthenticated health probe.
SERVICE_NAME: Final[str] = "desk-signer"

#: Highest TCP port number (ephemeral 0 is allowed; the CLI requires 1+).
MAX_PORT: Final[int] = 65535

#: One send call: canonical approved bytes in, terminal outcome and ref out.
SendFn = Callable[[bytes], tuple[SendOutcome, str]]


class SignerConfigError(ValueError):
    """Bad signer configuration: refused before any socket binds."""


class SignerOrderError(PumpgrokError):
    """The send pipeline left the single-send step order; refused."""

    code = "send_order_violated"


class _Refused(Exception):
    """One submit check failed; carries the refusal mapping for the desk."""

    def __init__(self, reason: str, step: str | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.step = step

    @property
    def refusal(self) -> dict[str, Any]:
        """Refusal mapping answering the refused submit."""
        payload: dict[str, Any] = {"type": "refused", "reason": self.reason}
        if self.step is not None:
            payload["step"] = self.step
        return payload


def is_loopback_host(host: str) -> bool:
    """True iff the bind host is loopback."""
    return host.strip().lower() in LOOPBACK_HOSTS


def _utc_day() -> str:
    return datetime.now(UTC).date().isoformat()


def validate_bind_host(host: str) -> None:
    """Refuse any non-loopback bind before a socket is created."""
    if not is_loopback_host(host):
        raise SignerConfigError(f"refused signer bind on non-loopback host {host!r}")


def encode_message(payload: dict[str, Any]) -> bytes:
    """Length-prefixed JSON encoding of one message."""
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    if len(body) > MAX_MESSAGE_BYTES:
        raise SignerConfigError(f"message of {len(body)} bytes exceeds the 1 MiB cap")
    return PREFIX.pack(len(body)) + body


def _recv_exact(conn: socket.socket, count: int) -> bytes:
    chunks: list[bytes] = []
    remaining = count
    while remaining > 0:
        chunk = conn.recv(remaining)
        if not chunk:
            raise ConnectionError("peer closed the connection mid-message")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def decode_message(conn: socket.socket) -> dict[str, Any]:
    """Read one length-prefixed JSON object; garbage closes the connection."""
    prefix = _recv_exact(conn, PREFIX.size)
    (length,) = PREFIX.unpack(prefix)
    if length == 0 or length > MAX_MESSAGE_BYTES:
        raise ConnectionError(f"message length {length} is outside 1..1MiB")
    try:
        raw = json.loads(_recv_exact(conn, length).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ConnectionError(f"message is not JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConnectionError("message is not a JSON object")
    return raw


class SignerServer:
    """Sequential loopback IPC server over one signer pipeline."""

    def __init__(  # noqa: PLR0913 - pipeline wiring inputs, keyword-only after host/port
        self,
        host: str,
        port: int,
        *,
        attest_key: bytes,
        policy: Policy,
        nonces: NonceWindow,
        store: SignedStore,
        send: SendFn | None = None,
        timeout: float = 5.0,
        transport: SendTransport | None = None,
        today: Callable[[], str] = _utc_day,
    ) -> None:
        if transport is not None:
            if send is not None:
                raise SignerConfigError("pass either a send callable or a transport, not both")
            send = transport.send
        if send is None:
            raise SignerConfigError("a send callable or a send transport is required")
        validate_bind_host(host)
        if not 0 <= port <= MAX_PORT:
            raise SignerConfigError(f"port {port} is outside 0..{MAX_PORT}")
        if timeout <= 0:
            raise SignerConfigError(f"timeout {timeout} must be positive")
        self._host = host
        self._port = port
        self._attest_key = attest_key
        self._policy = policy
        self._nonces = nonces
        self._store = store
        self._send = send
        self._timeout = timeout
        self._today = today
        self._listener: socket.socket | None = None
        self._stopping = False

    @property
    def host(self) -> str:
        """Configured bind host (always loopback)."""
        return self._host

    def bind(self) -> int:
        """Bind the loopback listener; return the bound port (0 = ephemeral)."""
        validate_bind_host(self._host)
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((self._host, self._port))
        listener.listen(1)
        self._listener = listener
        bound = listener.getsockname()
        return int(bound[1])

    def close(self) -> None:
        """Stop serving and release the listener."""
        self._stopping = True
        listener, self._listener = self._listener, None
        if listener is not None:
            listener.close()

    def serve_forever(self) -> None:
        """Accept and serve connections sequentially until closed."""
        if self._listener is None:
            self.bind()
        listener = self._listener
        assert listener is not None
        while not self._stopping:
            try:
                conn, _peer = listener.accept()
            except OSError:
                break
            with conn:
                conn.settimeout(self._timeout)
                self.serve_connection(conn)

    def serve_once(self) -> None:
        """Accept and serve a single connection (tests, deterministic)."""
        if self._listener is None:
            self.bind()
        listener = self._listener
        assert listener is not None
        conn, _peer = listener.accept()
        with conn:
            conn.settimeout(self._timeout)
            self.serve_connection(conn)

    def serve_connection(self, conn: socket.socket) -> None:
        """Serve hello/submit/health messages on one connection, in order."""
        handshake: str | None = None
        while not self._stopping:
            try:
                message = decode_message(conn)
            except OSError:  # peer gone or idle past the timeout
                break
            try:
                reply = self._dispatch(message, handshake)
            except Exception:  # one bad message must not stop the listener
                _LOG.exception("signer failed handling a message; refused")
                self._stop_after_reply(conn, {"type": "refused", "reason": "internal signer error"})
                break
            if reply is None:
                break
            next_handshake, payload = reply
            handshake = next_handshake if next_handshake is not None else handshake
            try:
                conn.sendall(encode_message(payload))
            except OSError:
                break

    @staticmethod
    def _stop_after_reply(conn: socket.socket, payload: dict[str, Any]) -> None:
        try:
            conn.sendall(encode_message(payload))
        except OSError:
            _LOG.warning("peer left before the refusal was delivered")

    def _dispatch(
        self, message: dict[str, Any], handshake: str | None
    ) -> tuple[str | None, dict[str, Any]] | None:
        kind = message.get("type")
        if kind == "health":
            return (None, {"ok": True, "service": SERVICE_NAME})
        if kind == "hello":
            nonce = fresh_nonce()
            attestation = build_attestation(
                key=self._attest_key, policy_digest=allowlist_digest(), nonce=nonce
            )
            return (nonce, {"type": "attestation", **attestation.to_mapping()})
        if kind == "submit":
            return (None, self._submit(message, handshake))
        return (None, {"type": "refused", "reason": f"unknown message type {kind!r}"})

    def _submit(self, message: dict[str, Any], handshake: str | None) -> dict[str, Any]:
        try:
            frame, approved, spend = self._checked_frame(message, handshake)
        except _Refused as exc:
            return exc.refusal
        steps = ["signed_row_fsync"]
        try:
            result: SendResult = self._store.attempt(frame.frame_id, approved, self._send, spend)
        except FrameAlreadySettled as exc:
            return {"type": "refused", "reason": str(exc)}
        steps.append("send")
        if steps != list(SEND_ORDER):
            raise SignerOrderError(f"send pipeline left {SEND_ORDER}: {steps}")
        return {
            "attempts": result.attempts,
            "outcome": result.outcome.value,
            "ref": result.ref,
            "type": "result",
        }

    def _checked_frame(
        self, message: dict[str, Any], handshake: str | None
    ) -> tuple[Frame, bytes, Spend]:
        """Gate one submit frame; return it, its approved bytes and its daily spend."""
        if handshake is None or message.get("nonce") != handshake:
            raise _Refused("attestation required before submit")
        raw_frame = message.get("frame")
        if not isinstance(raw_frame, Mapping):
            raise _Refused("frame must be a mapping")
        try:
            frame = Frame.from_mapping(raw_frame)
        except FrameRejected as exc:
            raise _Refused(str(exc)) from exc
        if self._store.is_settled(frame.frame_id):
            raise _Refused(f"frame {frame.frame_id} was already sent")
        try:
            self._nonces.accept(frame.nonce)
        except NonceRejected as exc:
            raise _Refused(str(exc)) from exc
        decision = self._policy.evaluate(frame)
        if not decision.allowed:
            raise _Refused(f"{decision.step}: {decision.reason}", step=decision.step)
        spend = Spend(
            day=self._today(),
            lamports=sum(item.amount_lamports for item in frame.instructions),
        )
        total = self._store.lamports_signed_on(spend.day) + spend.lamports
        if total > self._policy.max_daily_lamports:
            raise _Refused(
                f"deny_daily_cap: {total} lamports on {spend.day} exceeds "
                f"{self._policy.max_daily_lamports}",
                step="deny_daily_cap",
            )
        return frame, decision.approved, spend

    @staticmethod
    def parse_attestation_reply(payload: dict[str, Any]) -> Attestation:
        """Parse one attestation reply mapping; fail closed on shape."""
        if payload.get("type") != "attestation":
            raise ConnectionError(f"expected an attestation, got {payload.get('type')!r}")
        return Attestation.from_mapping(payload)
