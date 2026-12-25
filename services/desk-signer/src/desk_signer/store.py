"""Durable single-send store: the SIGNED row is fsynced before any send (LIV-09).

One JSONL row per frame id. ``record_signed`` appends the SIGNED row and
fsyncs it before the send call ever runs (``SEND_ORDER``); ``mark_settled``
appends the terminal row afterwards. A retried frame id is never sent twice:
``is_settled`` reports rows from any attempt and ``record_signed`` refuses a
frame id the store has already seen. ``pending_frames`` lists frames with no
confirmed/failed row: signed-only rows (send may never have run) and unknown
rows (send ran, confirmation unknown). Explicit reconcile resolves them from
chain state by ref; restart recovery replays the store without resending
terminal frames.
"""

from __future__ import annotations

import base64
import json
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from pumpgrok.core.errors import PumpgrokError
from pumpgrok.core.signer_protocol import MAX_SEND_RETRIES, SendOutcome, SendResult

#: One send call: canonical approved bytes in, terminal outcome and ref out.
SendOnceFn = Callable[[bytes], tuple[SendOutcome, str]]

_LOG = logging.getLogger(__name__)

#: Row status for a SIGNED-but-unconfirmed frame (send ran at most once).
STATUS_SIGNED: Final[str] = "signed"


class FrameAlreadySettled(PumpgrokError):
    """A frame id the store has already seen; it is never sent twice."""

    code = "frame_already_settled"


@dataclass(frozen=True)
class Row:
    """One durable row: a frame id, its canonical bytes, and its status."""

    frame_id: str
    canonical_b64: str
    status: str
    ref: str = ""
    day: str = ""
    lamports: int = 0


@dataclass(frozen=True)
class Spend:
    """What one SIGNED frame counts against the daily cap."""

    day: str = ""
    lamports: int = 0


#: A frame that counts against no day.
NO_SPEND: Final[Spend] = Spend()


def _parse_row(raw: dict[str, Any]) -> Row:
    frame_id = raw.get("frame_id")
    canonical_b64 = raw.get("canonical_b64")
    status = raw.get("status")
    ref = raw.get("ref", "")
    if not isinstance(frame_id, str) or not frame_id:
        raise ValueError(f"row has a bad frame_id: {frame_id!r}")
    if not isinstance(canonical_b64, str):
        raise ValueError("row has a bad canonical_b64")
    if not isinstance(status, str) or not status:
        raise ValueError(f"row has a bad status: {status!r}")
    if not isinstance(ref, str):
        raise ValueError("row has a bad ref")
    day = raw.get("day", "")
    lamports = raw.get("lamports", 0)
    if not isinstance(day, str):
        raise ValueError("row has a bad day")
    if not isinstance(lamports, int) or isinstance(lamports, bool) or lamports < 0:
        raise ValueError("row has a bad lamports")
    return Row(
        frame_id=frame_id,
        canonical_b64=canonical_b64,
        status=status,
        ref=ref,
        day=day,
        lamports=lamports,
    )


class SignedStore:
    """Append-only JSONL store of SIGNED rows and terminal outcomes."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._rows: list[Row] = []
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    self._rows.append(_parse_row(json.loads(line)))

    @property
    def path(self) -> Path:
        """Backing file holding the durable rows."""
        return self._path

    def _append(self, row: Row) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path, "a", encoding="utf-8") as handle:
            handle.write(
                json.dumps(
                    {
                        "canonical_b64": row.canonical_b64,
                        "day": row.day,
                        "frame_id": row.frame_id,
                        "lamports": row.lamports,
                        "ref": row.ref,
                        "status": row.status,
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                )
                + "\n"
            )
            handle.flush()
            os.fsync(handle.fileno())
        self._rows.append(row)

    def record_signed(self, frame_id: str, canonical: bytes, spend: Spend = NO_SPEND) -> None:
        """Fsync the SIGNED row before the send call; refuse repeats."""
        if not frame_id:
            raise ValueError("frame_id must be non-empty")
        if any(row.frame_id == frame_id for row in self._rows):
            raise FrameAlreadySettled(f"frame {frame_id} was already recorded", frame_id=frame_id)
        self._append(
            Row(
                frame_id=frame_id,
                canonical_b64=base64.b64encode(canonical).decode("ascii"),
                status=STATUS_SIGNED,
                day=spend.day,
                lamports=spend.lamports,
            )
        )

    def lamports_signed_on(self, day: str) -> int:
        """Total signed on one day, whatever each frame's outcome turned out to be."""
        return sum(
            row.lamports for row in self._rows if row.status == STATUS_SIGNED and row.day == day
        )

    def is_settled(self, frame_id: str) -> bool:
        """True when a terminal row exists for the frame id (never resend)."""
        return any(row.frame_id == frame_id and row.status != STATUS_SIGNED for row in self._rows)

    def mark_settled(self, frame_id: str, outcome: SendOutcome, ref: str = "") -> None:
        """Append the terminal row for one frame id after its one attempt."""
        self._append(
            Row(
                frame_id=frame_id,
                canonical_b64=self._canonical_of(frame_id),
                status=outcome.value,
                ref=ref,
            )
        )

    def mark_unknown(self, frame_id: str, ref: str) -> None:
        """Record that a send ran with unknown confirmation (operator recovery).

        Used when the signer crashed after the send returned but before the
        terminal row was appended and the ref was recovered out of band
        (transport logs). The frame stays reconcile-eligible but is settled
        against resends: it is never sent twice. Empty refs are refused:
        without a ref the chain cannot resolve the row.
        """
        if not ref:
            raise ValueError("mark_unknown requires the send ref")
        self._append(
            Row(
                frame_id=frame_id,
                canonical_b64=self._canonical_of(frame_id),
                status=SendOutcome.UNKNOWN.value,
                ref=ref,
            )
        )

    def pending_frames(self) -> tuple[str, ...]:
        """Frame ids with no confirmed/failed row, in first-seen order."""
        resolved = {
            row.frame_id
            for row in self._rows
            if row.status in (SendOutcome.CONFIRMED.value, SendOutcome.FAILED.value)
        }
        ordered: list[str] = []
        for row in self._rows:
            if row.frame_id not in resolved and row.frame_id not in ordered:
                ordered.append(row.frame_id)
        return tuple(ordered)

    def latest_ref(self, frame_id: str) -> str:
        """Latest non-empty send ref for one frame id, or empty."""
        ref = ""
        for row in self._rows:
            if row.frame_id == frame_id and row.ref:
                ref = row.ref
        return ref

    def rows_for(self, frame_id: str) -> tuple[Row, ...]:
        """Every durable row for one frame id, oldest first."""
        return tuple(row for row in self._rows if row.frame_id == frame_id)

    def _canonical_of(self, frame_id: str) -> str:
        for row in self._rows:
            if row.frame_id == frame_id:
                return row.canonical_b64
        return ""

    def attempt(
        self, frame_id: str, approved: bytes, send_once: SendOnceFn, spend: Spend = NO_SPEND
    ) -> SendResult:
        """Run the one single-send attempt for a frame id.

        The SIGNED row is fsynced before the send call (``SEND_ORDER``); then
        exactly one ``send_once`` call runs. A transport failure is an UNKNOWN
        outcome, returned never retried. A repeated frame id is refused by
        ``record_signed`` and never resent. If the outcome row cannot be written
        after the send, the answer is UNKNOWN: the SIGNED row stays pending for
        operator reconcile.
        """
        self.record_signed(frame_id, approved, spend)
        try:
            outcome, ref = send_once(approved)
        except Exception:
            outcome, ref = SendOutcome.UNKNOWN, ""
        try:
            self.mark_settled(frame_id, outcome, ref)
        except OSError:
            _LOG.exception("frame %s: outcome %s ref %r not recorded", frame_id, outcome.value, ref)
            outcome = SendOutcome.UNKNOWN
        return SendResult(outcome=outcome, attempts=MAX_SEND_RETRIES + 1, ref=ref)
