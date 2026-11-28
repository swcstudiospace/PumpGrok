"""Shadow-live recorder (LIV-12, criterion 15).

Accepts the same order requests the live path would send and records each
intended place frame plus the expected-versus-simulated gap (expected fill
from quote/simulate inputs versus the simulated outcome). It never emits a
send frame: any send attempt is refused and journaled, so zero place frames
reach the signer.

Structural guarantee: this module holds no reference to the signer client
and no send path; the recorder owns no transport handle at all.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, NoReturn

from pumpgrok.core.errors import PumpgrokError

__all__ = [
    "IntendedFrame",
    "ShadowGap",
    "ShadowRecorder",
    "ShadowSendRefused",
]


class ShadowSendRefused(PumpgrokError):
    """A send was attempted in shadow mode; refused and journaled."""

    code = "shadow_send_refused"


@dataclass(frozen=True)
class IntendedFrame:
    """One order request the live path would have sent."""

    ticket_id: str
    side: str
    mint: str
    amount_lamports: int
    expected_fill_lamports: int
    simulated_fill_lamports: int
    expected_basis: str = "quote"
    simulated_basis: str = "simulate"


@dataclass(frozen=True)
class ShadowGap:
    """The expected-versus-simulated gap for one intended frame."""

    ticket_id: str
    expected_fill_lamports: int
    simulated_fill_lamports: int
    gap_lamports: int
    expected_basis: str
    simulated_basis: str


@dataclass
class ShadowRecorder:
    """Records intended frames and their gaps; never sends."""

    _frames: list[IntendedFrame] = field(default_factory=list)
    _journal: list[Mapping[str, Any]] = field(default_factory=list)

    def record(self, frame: IntendedFrame | None) -> ShadowGap:
        """Record one intended place frame and return its gap."""
        if frame is None:
            raise ShadowSendRefused("shadow cannot record a missing frame")
        if not frame.ticket_id:
            raise ShadowSendRefused("shadow cannot record a frame without a ticket id")
        if frame.amount_lamports <= 0:
            raise ShadowSendRefused("shadow cannot record a non-positive amount")
        self._frames.append(frame)
        return ShadowGap(
            ticket_id=frame.ticket_id,
            expected_fill_lamports=frame.expected_fill_lamports,
            simulated_fill_lamports=frame.simulated_fill_lamports,
            gap_lamports=frame.simulated_fill_lamports - frame.expected_fill_lamports,
            expected_basis=frame.expected_basis,
            simulated_basis=frame.simulated_basis,
        )

    def attempted_send(self, ticket_id: str = "") -> NoReturn:
        """Refuse a send attempt in shadow mode and journal it."""
        self._journal.append(
            {"event": "shadow_send_refused", "ticket_id": ticket_id or "unknown"}
        )
        raise ShadowSendRefused(
            f"shadow mode never sends (ticket {ticket_id or 'unknown'})",
            ticket_id=ticket_id or "unknown",
        )

    @property
    def frames(self) -> tuple[IntendedFrame, ...]:
        """Every intended place frame recorded so far."""
        return tuple(self._frames)

    @property
    def journal(self) -> tuple[Mapping[str, Any], ...]:
        """Every refused send attempt, in order."""
        return tuple(self._journal)

    @property
    def sent_count(self) -> int:
        """Frames emitted toward a venue or signer: always zero."""
        return 0
