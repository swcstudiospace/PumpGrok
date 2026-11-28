"""Socket attestation: the signer proves its policy identity on connect (LIV-08).

Handshake, per connection:

1. the desk opens the loopback socket and sends ``hello``,
2. the signer replies with its attestation: the digest of the canonical
   allowlist it enforces, a fresh random nonce, and an HMAC over both under
   the shared attestation key,
3. the desk verifies the MAC and the digest *before* sending any frame.

No attestation, no frames: a submit on a connection that never completed the
handshake is refused, and a MAC or digest mismatch fails closed. The key
arrives only through the signer process environment
(``DESK_SIGNER_ATTEST_KEY``) and is never logged.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

from pumpgrok.core.errors import PumpgrokError

#: Environment variable holding the shared attestation key (never logged).
ATTEST_KEY_ENV: Final[str] = "DESK_SIGNER_ATTEST_KEY"

#: Minimum attestation key length, mirroring the gateway token floor.
ATTEST_KEY_MIN_BYTES: Final[int] = 32


class AttestationError(PumpgrokError):
    """Attestation failed or was skipped; no frame may be sent."""

    code = "attestation_failed"


@dataclass(frozen=True)
class Attestation:
    """One signer identity claim: allowlist digest, fresh nonce, and MAC."""

    policy_digest: str
    nonce: str
    mac: str

    def to_mapping(self) -> dict[str, str]:
        """JSON-safe form sent over the socket."""
        return {"policy_digest": self.policy_digest, "nonce": self.nonce, "mac": self.mac}

    @staticmethod
    def from_mapping(raw: Mapping[str, Any]) -> Attestation:
        """Parse and validate one attestation mapping; fail closed on shape."""
        try:
            digest = raw["policy_digest"]
            nonce = raw["nonce"]
            mac = raw["mac"]
        except (KeyError, TypeError) as exc:
            raise AttestationError(f"attestation is missing fields: {exc}") from exc
        if not all(isinstance(part, str) and part for part in (digest, nonce, mac)):
            raise AttestationError("attestation fields must be non-empty strings")
        return Attestation(policy_digest=digest, nonce=nonce, mac=mac)


def load_attest_key(environ: Mapping[str, str] | None = None) -> bytes:
    """Read the attestation key from the process environment (fail closed)."""
    source = os.environ if environ is None else environ
    raw = (source.get(ATTEST_KEY_ENV) or "").strip()
    if not raw:
        raise AttestationError(f"{ATTEST_KEY_ENV} is not set")
    key = raw.encode()
    if len(key) < ATTEST_KEY_MIN_BYTES:
        raise AttestationError(f"{ATTEST_KEY_ENV} is shorter than {ATTEST_KEY_MIN_BYTES} bytes")
    return key


def _mac(key: bytes, policy_digest: str, nonce: str) -> str:
    material = f"{policy_digest}.{nonce}".encode()
    return hmac.new(key, material, hashlib.sha256).hexdigest()


def fresh_nonce() -> str:
    """One unpredictable handshake nonce per connection."""
    return secrets.token_hex(16)


def build_attestation(*, key: bytes, policy_digest: str, nonce: str) -> Attestation:
    """Sign one policy digest with the attestation key for one connection."""
    if not key:
        raise AttestationError("attestation key is empty")
    if not policy_digest:
        raise AttestationError("policy digest is empty")
    if not nonce:
        raise AttestationError("handshake nonce is empty")
    return Attestation(
        policy_digest=policy_digest, nonce=nonce, mac=_mac(key, policy_digest, nonce)
    )


def verify_attestation(
    candidate: Attestation, *, key: bytes, expected_digest: str
) -> None:
    """Verify one attestation; raise on any mismatch (fail closed)."""
    if not key:
        raise AttestationError("attestation key is empty")
    if not expected_digest:
        raise AttestationError("expected policy digest is empty")
    if not hmac.compare_digest(candidate.policy_digest, expected_digest):
        raise AttestationError("attestation policy digest does not match")
    if not hmac.compare_digest(candidate.mac, _mac(key, candidate.policy_digest, candidate.nonce)):
        raise AttestationError("attestation MAC does not verify")
