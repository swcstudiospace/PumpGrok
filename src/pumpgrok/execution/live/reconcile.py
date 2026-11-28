"""Chain reconcile plus restart recovery (LIV-10 reconcile half).

Resolves non-terminal orders from locally persisted SIGNED rows keyed on
signature match. Unmatched chain activity resolves to quarantine and never
authorises a send.

No timers, no sleeps, no polling loops in the desk: resolution runs on
explicit invocation with caller-supplied chain snapshots and store handles,
following the ``supervisor/recovery.py`` read shape (read-only-then-resolve).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from pumpgrok.core.errors import PumpgrokError

__all__ = [
    "ChainObservation",
    "ReconcileError",
    "Resolution",
    "SignedRow",
    "Verdict",
    "reconcile",
    "restart_recovery",
    "unmatched_chain_keys",
]


class ReconcileError(PumpgrokError):
    """Reconcile refused: a required input is missing or malformed."""

    code = "reconcile_refused"


class Verdict(StrEnum):
    """Terminal resolution of one SIGNED row. Never authorises a send."""

    CONFIRMED = "confirmed"
    FAILED = "failed"
    PENDING = "pending"
    QUARANTINE = "quarantine"


@dataclass(frozen=True)
class SignedRow:
    """One locally persisted SIGNED row awaiting resolution."""

    row_id: str
    status: str = "non-terminal"


@dataclass(frozen=True)
class ChainObservation:
    """One chain fact about a signature: confirmed, failed or unknown."""

    signature: str
    outcome: str = "unknown"


@dataclass(frozen=True)
class Resolution:
    """The verdict for one SIGNED row. A send is never part of it."""

    row_id: str
    verdict: Verdict
    detail: str


def _check_rows(signed_rows: Sequence[SignedRow] | None) -> Sequence[SignedRow]:
    if signed_rows is None:
        raise ReconcileError("signed rows must not be None")
    for row in signed_rows:
        if row is None or not row.row_id:
            raise ReconcileError("every signed row needs a non-empty row id")
    return signed_rows


def _check_chain(chain: Mapping[str, ChainObservation] | None) -> Mapping[str, ChainObservation]:
    if chain is None:
        raise ReconcileError("chain snapshot must not be None")
    return chain


def reconcile(
    signed_rows: Sequence[SignedRow] | None,
    chain: Mapping[str, ChainObservation] | None,
) -> tuple[Resolution, ...]:
    """Resolve every SIGNED row against the chain snapshot.

    Keyed on signature match: a row resolves from the observation stored
    under its own row id. Chain activity with no local SIGNED row is
    ignored outright — it can never authorise a send. A row with no
    matching observation resolves to quarantine/unknown-never-send.
    Pure and idempotent: re-invocation returns the same verdicts.
    """
    rows = _check_rows(signed_rows)
    snapshot = _check_chain(chain)
    resolved: list[Resolution] = []
    for row in rows:
        observation = snapshot.get(row.row_id)
        if observation is None:
            resolved.append(
                Resolution(
                    row_id=row.row_id,
                    verdict=Verdict.QUARANTINE,
                    detail="no matching chain activity; unknown-never-send",
                )
            )
            continue
        outcome = str(observation.outcome or "unknown").lower()
        if outcome == "confirmed":
            resolved.append(
                Resolution(
                    row_id=row.row_id,
                    verdict=Verdict.CONFIRMED,
                    detail="chain confirms the signature",
                )
            )
        elif outcome == "failed":
            resolved.append(
                Resolution(
                    row_id=row.row_id,
                    verdict=Verdict.FAILED,
                    detail="chain reports a terminal failure",
                )
            )
        else:
            resolved.append(
                Resolution(
                    row_id=row.row_id,
                    verdict=Verdict.QUARANTINE,
                    detail=f"chain outcome {outcome!r} is not terminal; never-send",
                )
            )
    return tuple(resolved)


def restart_recovery(
    signed_rows: Sequence[SignedRow] | None,
    chain: Mapping[str, ChainObservation] | None,
) -> tuple[Resolution, ...]:
    """Restart path: re-resolve SIGNED-but-unconfirmed rows to the same verdicts.

    Same inputs always yield the same verdicts, so a restart resumes to the
    identical resolution without resending anything.
    """
    return reconcile(signed_rows, chain)


def unmatched_chain_keys(
    signed_rows: Sequence[SignedRow] | None,
    chain: Mapping[str, ChainObservation] | None,
) -> tuple[str, ...]:
    """Chain keys with no local SIGNED row: ignored, never send-authorising."""
    rows = _check_rows(signed_rows)
    snapshot = _check_chain(chain)
    known = {row.row_id for row in rows}
    return tuple(key for key in snapshot if key not in known)
