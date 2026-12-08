"""Injectable send transport for the desk signer (SPE-41351).

The signer pipeline never talks to a chain directly: after policy approval
and the durable SIGNED row, the one send attempt goes through a
:class:`SendTransport`. Production wiring supplies no transport, so
:func:`default_transport` returns :class:`RefusingTransport` and the service
stays fail-closed: its ``send`` raises, the store settles the frame UNKNOWN,
and nothing is ever reported as a faked success.

Tests and future runbook wiring inject their own transport (a fake in the
test suite; no network, no RPC endpoint and no key material lives in this
module or in any transport defined here).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from pumpgrok.core.errors import PumpgrokError
from pumpgrok.core.signer_protocol import SendOutcome

#: One transport call: policy-approved bytes in, terminal outcome and ref out.
TransportResult = tuple[SendOutcome, str]


class TransportNotWiredError(PumpgrokError):
    """No production send transport is configured; the send is refused."""

    code = "transport_not_wired"


class SendTransport(Protocol):
    """Boundary for the signer's single send attempt.

    An implementation receives exactly the policy-approved bytes, performs
    at most one send attempt, and returns its terminal outcome plus the
    chain reference (empty when there is none). Raising is allowed: the
    store converts a raised transport into an UNKNOWN outcome and never
    retries (``MAX_SEND_RETRIES`` is 0).
    """

    def send(self, approved: bytes) -> TransportResult:
        """Send ``approved`` bytes once; return (outcome, ref)."""
        ...


class RefusingTransport:
    """Fail-closed default transport: every send attempt is refused."""

    def send(self, approved: bytes) -> TransportResult:
        """Refuse the send; no production transport is wired."""
        raise TransportNotWiredError(
            f"no send transport is wired for {len(approved)} approved bytes; "
            "wire the chain sender per the signer runbook"
        )


class CallableTransport:
    """Adapt a plain callable to the :class:`SendTransport` interface."""

    def __init__(self, fn: Callable[[bytes], TransportResult]) -> None:
        self._fn = fn

    def send(self, approved: bytes) -> TransportResult:
        """Delegate the one send attempt to the wrapped callable."""
        return self._fn(approved)


def default_transport() -> SendTransport:
    """Return the production default transport (always the refusing one)."""
    return RefusingTransport()


def as_send_fn(transport: SendTransport) -> Callable[[bytes], TransportResult]:
    """Return ``transport.send`` in the callable shape the server/store take."""
    return transport.send
