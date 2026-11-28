"""Desk-side single-send signer contract (LIV-09, protocol half of criterion 12).

Types only: this file fixes what the future desk-signer service and the live
send path must both satisfy, without providing either. No socket or HTTP
client, no chain SDK import, no send path, no key storage, no key material.

The single-send order, from the plan:

- the SIGNED row is fsynced before the RPC send call (``SEND_ORDER``),
- at most one send attempt per row (``MAX_SEND_RETRIES`` is 0),
- an UNKNOWN outcome is returned, never retried (``RETRY_ON_UNKNOWN`` is False).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Protocol

__all__ = [
    "MAX_SEND_RETRIES",
    "RETRY_ON_UNKNOWN",
    "SEND_ORDER",
    "SendOutcome",
    "SendRequest",
    "SendResult",
    "SignerProtocol",
    "may_retry",
]

#: At most one send attempt per SIGNED row. There is no second attempt.
MAX_SEND_RETRIES: Final[int] = 0

#: An UNKNOWN confirmation outcome is returned, never retried.
RETRY_ON_UNKNOWN: Final[bool] = False

#: The SIGNED row is durable before the send call runs. The tuple order is
#: the contract: index 0 first.
SEND_ORDER: Final[tuple[str, str]] = ("signed_row_fsync", "send")


class SendOutcome(StrEnum):
    """Terminal outcome of the one send attempt."""

    CONFIRMED = "confirmed"
    FAILED = "failed"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class SendRequest:
    """One single-send attempt.

    ``signed_row_id`` names the already-fsynced SIGNED row this attempt
    settles; ``transaction_b64`` carries the pre-built transaction bytes.
    No keys travel with the request.
    """

    signed_row_id: str
    transaction_b64: str = ""


@dataclass(frozen=True)
class SendResult:
    """Outcome of the one attempt. ``attempts`` is always 1."""

    outcome: SendOutcome
    attempts: int = 1
    ref: str = ""


def may_retry(outcome: SendOutcome | str, attempt: int) -> bool:
    """Single-send retry policy: never retry, whatever the outcome.

    ``MAX_SEND_RETRIES`` is 0, so even ``FAILED`` gets no second attempt,
    and ``UNKNOWN`` is returned to the caller instead of being resubmitted.
    ``attempt`` is accepted so future call sites read naturally; it is
    ignored because zero retries are allowed from attempt zero on.
    """
    _ = (outcome, attempt)
    return False


class SignerProtocol(Protocol):
    """Boundary the desk-signer service and the live send path implement.

    The implementation sends at most once for the SIGNED row named by the
    request, which is already fsynced before this call. It returns UNKNOWN
    instead of resubmitting when confirmation times out.
    """

    @property
    def max_retries(self) -> int:
        """Always 0 (``MAX_SEND_RETRIES``)."""
        ...

    def submit(self, request: SendRequest) -> SendResult:
        """Send at most once for ``request.signed_row_id``."""
        ...
