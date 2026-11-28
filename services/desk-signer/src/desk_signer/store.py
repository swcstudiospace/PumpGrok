"""Durable single-send store: the SIGNED row is fsynced before any send (LIV-09).

One JSONL row per frame id. ``record_signed`` appends the SIGNED row and
fsyncs it before the send call ever runs (``SEND_ORDER``); ``mark_settled``
appends the terminal row afterwards. A retried frame id is never sent twice:
``is_settled`` reports terminal rows and ``record_signed`` refuses a frame id
the store has already seen. ``pending`` lists SIGNED-but-unconfirmed rows for
explicit reconcile or restart recovery, which replays without resending
terminal frames.
"""

from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from pumpgrok.core.errors import PumpgrokError
from pumpgrok.core.signer_protocol import MAX_SEND_RETRIES, SendOutcome, SendResult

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
    return Row(frame_id=frame_id, canonical_b64=canonical_b64, status=status, ref=ref)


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
                        "frame_id": row.frame_id,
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

    def record_signed(self, frame_id: str, canonical: bytes) -> None:
        """Fsync the SIGNED row before the send call; refuse repeats."""
        if not frame_id:
            raise ValueError("frame_id must be non-empty")
        if any(row.frame_id == frame_id for row in self._rows):
            raise FrameAlreadySettled(
                f"frame {frame_id} was already recorded", frame_id=frame_id
            )
        self._append(
            Row(
                frame_id=frame_id,
                canonical_b64=base64.b64encode(canonical).decode("ascii"),
                status=STATUS_SIGNED,
            )
        )

    def is_settled(self, frame_id: str) -> bool:
        """True when a terminal row exists for the frame id (never resend)."""
        return any(
            row.frame_id == frame_id and row.status != STATUS_SIGNED for row in self._rows
        )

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

    def pending(self) -> tuple[Row, ...]:
        """SIGNED-but-unconfirmed rows, for explicit reconcile or recovery."""
        settled = {row.frame_id for row in self._rows if row.status != STATUS_SIGNED}
        return tuple(
            row for row in self._rows if row.status == STATUS_SIGNED and row.frame_id not in settled
        )

    def rows_for(self, frame_id: str) -> tuple[Row, ...]:
        """Every durable row for one frame id, oldest first."""
        return tuple(row for row in self._rows if row.frame_id == frame_id)

    def _canonical_of(self, frame_id: str) -> str:
        for row in self._rows:
            if row.frame_id == frame_id:
                return row.canonical_b64
        return ""

    def single_send_attempts(self) -> int:
        """Attempts allowed per frame: ``MAX_SEND_RETRIES`` + the one attempt."""
        return MAX_SEND_RETRIES + 1

    def settle_result(self, outcome: SendOutcome, ref: str = "") -> SendResult:
        """Terminal result of the one attempt (attempts is always 1)."""
        return SendResult(outcome=outcome, attempts=self.single_send_attempts(), ref=ref)
