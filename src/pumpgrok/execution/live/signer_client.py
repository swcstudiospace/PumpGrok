"""Loopback IPC client for the segregated desk-signer (LIV-09 desk half).

Speaks the length-prefixed JSON framing the signer serves on 127.0.0.1. One
frame goes out per SIGNED row, and the SIGNED row is fsynced before the frame
(``submit_signed`` runs the caller-provided fsync hook first, per
``SEND_ORDER``). At most one frame per row (``MAX_SEND_RETRIES`` is 0) and an
UNKNOWN outcome is returned, never retried. The desk verifies the signer
attestation on every connection before sending any frame.

Holds no key material: the attestation key arrives as an explicit constructor
argument from operator wiring, never from desk config and never from the
environment. Imports stdlib plus protocol types and typed errors only: no
venue SDK, no key tools, no retry loop.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import socket
import struct
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from pumpgrok.core.errors import PumpgrokError
from pumpgrok.core.signer_protocol import (
    MAX_SEND_RETRIES,
    SendOutcome,
    SendRequest,
    SendResult,
    SignerProtocol,
    may_retry,
)

#: Largest accepted framing payload (signer-side cap, mirrored here).
MAX_MESSAGE_BYTES: Final[int] = 1_048_576

#: Length prefix: one unsigned 32-bit big-endian integer.
PREFIX = struct.Struct("!I")

#: Hosts the client may dial (loopback only, like the signer bind).
LOOPBACK_HOSTS: Final[frozenset[str]] = frozenset({"127.0.0.1", "localhost", "::1"})

#: Default signer port (the dormant compose service publishes 127.0.0.1:8789).
DEFAULT_PORT: Final[int] = 8789

#: First usable frame nonce (the signer window starts at high-water 0).
FIRST_NONCE: Final[int] = 1

#: Instruction mapping keys the client forwards for the allowlist check.
_INSTRUCTION_KEYS: Final[tuple[str, ...]] = (
    "program",
    "name",
    "source",
    "destination",
    "amount_lamports",
)


class SignerConfigError(ValueError):
    """Bad client configuration; no socket is opened."""


class SignerAttestationError(PumpgrokError):
    """Signer attestation missing or failing; no frame was sent."""

    code = "signer_attestation"


class SignerRefused(PumpgrokError):
    """The signer refused the frame, or its reply was unusable; nothing sent twice."""

    code = "signer_refused"


class SignerConnectionError(PumpgrokError):
    """The loopback signer could not be reached; nothing was sent."""

    code = "signer_connection"


#: How the desk describes one row's instructions for the allowlist check.
DescribeInstructions = Callable[[SendRequest], tuple[Mapping[str, Any], ...]]


def _no_instructions(request: SendRequest) -> tuple[Mapping[str, Any], ...]:
    """Default describer: no instructions, so the signer policy refuses."""
    _ = request
    return ()


@dataclass(frozen=True)
class SignerEndpoint:
    """Where the segregated signer listens (loopback only)."""

    host: str = "127.0.0.1"
    port: int = DEFAULT_PORT


def _check_endpoint(endpoint: SignerEndpoint) -> None:
    if endpoint.host.strip().lower() not in LOOPBACK_HOSTS:
        raise SignerConfigError(f"refused non-loopback signer host {endpoint.host!r}")
    if not 1 <= endpoint.port <= 65535:
        raise SignerConfigError(f"signer port {endpoint.port} is outside 1..65535")


def _project_instruction(item: Mapping[str, Any]) -> dict[str, Any]:
    """Project one described instruction onto the wire keys (stable order)."""
    projected: dict[str, Any] = {}
    for key in _INSTRUCTION_KEYS:
        projected[key] = item.get(key, 0 if key == "amount_lamports" else "")
    return projected


def _check_described(described: Any) -> tuple[Mapping[str, Any], ...]:
    if not isinstance(described, tuple) or any(not isinstance(item, Mapping) for item in described):
        raise ValueError("describe_instructions must return a tuple of mappings")
    for item in described:
        if not isinstance(item.get("program"), str) or not isinstance(item.get("name"), str):
            raise ValueError("each instruction needs string program and name fields")
    return described


def _check_transaction_b64(raw: str) -> str:
    try:
        decoded = base64.b64decode(raw.encode("ascii"), validate=True)
    except (binascii.Error, ValueError, UnicodeEncodeError) as exc:
        raise ValueError(f"transaction_b64 is not valid base64: {exc}") from exc
    if not decoded:
        raise ValueError("transaction_b64 carries no transaction bytes")
    return raw


class DeskSignerClient(SignerProtocol):
    """``SignerProtocol`` over one loopback connection per submit."""

    def __init__(
        self,
        endpoint: SignerEndpoint,
        *,
        attest_key: bytes,
        policy_digest: str,
        describe_instructions: DescribeInstructions = _no_instructions,
        first_nonce: int = FIRST_NONCE,
        timeout: float = 5.0,
    ) -> None:
        _check_endpoint(endpoint)
        if not attest_key:
            raise SignerConfigError("attestation key is empty")
        if not policy_digest:
            raise SignerConfigError("policy digest is empty")
        if first_nonce < FIRST_NONCE:
            raise SignerConfigError(f"first_nonce {first_nonce} is below {FIRST_NONCE}")
        if timeout <= 0:
            raise SignerConfigError(f"timeout {timeout} must be positive")
        self._endpoint = endpoint
        self._attest_key = attest_key
        self._policy_digest = policy_digest
        self._describe = describe_instructions
        self._next_nonce = first_nonce - 1
        self._timeout = timeout

    @property
    def max_retries(self) -> int:
        """Always 0 (``MAX_SEND_RETRIES``): one frame per row, no second attempt."""
        return MAX_SEND_RETRIES

    def submit(self, request: SendRequest) -> SendResult:
        """Send at most one frame for the already-fsynced SIGNED row."""
        if not request.signed_row_id:
            raise ValueError("signed_row_id must be non-empty")
        transaction_b64 = _check_transaction_b64(request.transaction_b64)
        instructions = _check_described(self._describe(request))
        self._next_nonce += 1
        nonce = self._next_nonce
        frame = {
            "address_table_refs": [],
            "desk_blockhash": "",
            "final_bytes_b64": transaction_b64,
            "frame_id": request.signed_row_id,
            "instructions": [_project_instruction(item) for item in instructions],
            "nonce": nonce,
        }
        reply = self._round_trip(frame)
        return self._parse_result(reply, request.signed_row_id)

    def _round_trip(self, frame: dict[str, Any]) -> dict[str, Any]:
        try:
            sock = socket.create_connection(
                (self._endpoint.host, self._endpoint.port), timeout=self._timeout
            )
        except OSError as exc:
            raise SignerConnectionError(f"cannot reach signer: {exc}") from exc
        with sock:
            sock.settimeout(self._timeout)
            try:
                _send_message(sock, {"type": "hello"})
                attestation = _recv_message(sock)
                handshake = _verify_attestation(
                    attestation,
                    key=self._attest_key,
                    expected_digest=self._policy_digest,
                )
                _send_message(sock, {"type": "submit", "nonce": handshake, "frame": frame})
                return _recv_message(sock)
            except OSError as exc:
                raise SignerConnectionError(f"signer IPC failed: {exc}") from exc

    def _parse_result(self, reply: Mapping[str, Any], frame_id: str) -> SendResult:
        kind = reply.get("type")
        if kind == "refused":
            raise SignerRefused(f"signer refused frame {frame_id}: {reply.get('reason', '?')}")
        if kind != "result":
            raise SignerRefused(f"signer sent an unrecognized reply: {kind!r}")
        try:
            outcome = SendOutcome(str(reply.get("outcome", "")))
        except ValueError as exc:
            raise SignerRefused(f"signer sent an unrecognized outcome: {reply!r}") from exc
        ref = reply.get("ref", "")
        if not isinstance(ref, str):
            raise SignerRefused(f"signer sent a bad ref: {reply!r}")
        return SendResult(outcome=outcome, attempts=MAX_SEND_RETRIES + 1, ref=ref)


def submit_signed(
    *,
    fsync_row: Callable[[], None],
    client: DeskSignerClient,
    request: SendRequest,
) -> SendResult:
    """Persist-then-send: fsync the SIGNED row before the one IPC frame.

    Runs the caller-provided fsync hook first (``SEND_ORDER``), then exactly
    one ``submit``. The single-send tripwire refuses any future protocol
    change that would allow a retry.
    """
    fsync_row()
    result = client.submit(request)
    if may_retry(result.outcome, result.attempts):
        raise SignerRefused("single-send retry is refused")
    return result


def _send_message(sock: socket.socket, payload: dict[str, Any]) -> None:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    if len(body) > MAX_MESSAGE_BYTES:
        raise SignerConfigError(f"message of {len(body)} bytes exceeds the 1 MiB cap")
    sock.sendall(PREFIX.pack(len(body)) + body)


def _recv_exact(sock: socket.socket, count: int) -> bytes:
    chunks: list[bytes] = []
    remaining = count
    while remaining > 0:
        chunk = sock.recv(remaining)
        if not chunk:
            raise ConnectionError("signer closed the connection mid-message")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _recv_message(sock: socket.socket) -> dict[str, Any]:
    (length,) = PREFIX.unpack(_recv_exact(sock, PREFIX.size))
    if length == 0 or length > MAX_MESSAGE_BYTES:
        raise ConnectionError(f"message length {length} is outside 1..1MiB")
    try:
        raw = json.loads(_recv_exact(sock, length).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ConnectionError(f"signer message is not JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConnectionError("signer message is not a JSON object")
    return raw


def _verify_attestation(candidate: Mapping[str, Any], *, key: bytes, expected_digest: str) -> str:
    """Verify the attestation; return the handshake nonce (fail closed)."""
    digest = candidate.get("policy_digest")
    nonce = candidate.get("nonce")
    mac = candidate.get("mac")
    if candidate.get("type") != "attestation":
        raise SignerAttestationError("expected a signer attestation first")
    if not all(isinstance(part, str) and part for part in (digest, nonce, mac)):
        raise SignerAttestationError("attestation fields must be non-empty strings")
    if not hmac.compare_digest(str(digest), expected_digest):
        raise SignerAttestationError("attestation policy digest does not match")
    material = f"{digest}.{nonce}".encode()
    if not hmac.compare_digest(str(mac), hmac.new(key, material, hashlib.sha256).hexdigest()):
        raise SignerAttestationError("attestation MAC does not verify")
    return str(nonce)
