"""Idempotent live-ledger mirror plus the tx-failed halt latch (LIV-19).

- Stage, kill and halt rows mirror into the live ledger with replay-safe
  upserts keyed on row identity; re-mirroring changes nothing.
- Balance drift checks compare expected versus actual SOL and token
  balances with an explicit tolerance.
- A terminally failed on-chain send engages a halt latch that only an
  explicit human clear removes. There is no auto-clear path and no timer.

Unmatched chain activity never authorises a send: this module has no send
path at all.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, MutableMapping
from dataclasses import dataclass, field
from typing import Any

from pumpgrok.core.errors import PumpgrokError

__all__ = [
    "BalanceDrift",
    "HumanClearRequired",
    "MirrorError",
    "TxFailedLatch",
    "check_balances",
    "mirror_rows",
    "verify_signed_persisted",
]


class MirrorError(PumpgrokError):
    """A mirror input is missing or malformed (fail-closed)."""

    code = "mirror_refused"


class HumanClearRequired(PumpgrokError):
    """The halt latch needs an explicit human operator to clear."""

    code = "halt_human_clear_required"


@dataclass(frozen=True)
class BalanceDrift:
    """One SOL/token drift verdict: ``diverged`` True refuses the live path."""

    diverged: bool
    detail: str


def _row_key(row: Mapping[str, Any]) -> str:
    key = row.get("row_id")
    if not key:
        raise MirrorError("every mirrored row needs a non-empty row_id")
    if not isinstance(key, str):
        raise MirrorError("mirrored row_id must be a string")
    return key


def mirror_rows(
    ledger: MutableMapping[str, Mapping[str, Any]] | None,
    rows: Iterable[Mapping[str, Any]] | None,
) -> int:
    """Mirror stage/kill/halt rows into the live ledger, idempotently.

    Upserts are keyed on row identity (``row_id``): re-mirroring the same
    rows changes nothing and reports zero new rows. Returns the count of
    rows that were new or changed.
    """
    if ledger is None:
        raise MirrorError("live ledger mapping is required")
    if rows is None:
        raise MirrorError("mirrored rows are required")
    added = 0
    for row in rows:
        if row is None or not isinstance(row, Mapping):
            raise MirrorError("every mirrored row must be a mapping")
        key = _row_key(row)
        snapshot = dict(row)
        if ledger.get(key) != snapshot:
            ledger[key] = snapshot
            added += 1
    return added


def check_balances(
    expected_sol: int | None,
    actual_sol: int | None,
    expected_balances: Mapping[str, int] | None,
    actual_balances: Mapping[str, int] | None,
    tolerance_lamports: int = 0,
) -> BalanceDrift:
    """Flag SOL/token divergence beyond ``tolerance_lamports``."""
    if (
        expected_sol is None
        or actual_sol is None
        or expected_balances is None
        or actual_balances is None
    ):
        raise MirrorError("balance inputs must not be None")
    if tolerance_lamports < 0:
        raise MirrorError("tolerance must not be negative")
    if abs(actual_sol - expected_sol) > tolerance_lamports:
        return BalanceDrift(
            diverged=True,
            detail=f"SOL drift {actual_sol - expected_sol} exceeds tolerance",
        )
    expected_names = set(expected_balances)
    actual_names = set(actual_balances)
    if expected_names != actual_names:
        missing = sorted(expected_names - actual_names)
        extra = sorted(actual_names - expected_names)
        return BalanceDrift(
            diverged=True,
            detail=f"token set differs (missing={missing}, extra={extra})",
        )
    for name in sorted(expected_names):
        if abs(actual_balances[name] - expected_balances[name]) > tolerance_lamports:
            return BalanceDrift(
                diverged=True,
                detail=f"token {name} drifts beyond tolerance",
            )
    return BalanceDrift(diverged=False, detail="balances agree within tolerance")


def verify_signed_persisted(
    persisted_ids: Collection[str] | None,
    required_ids: Collection[str] | None,
) -> tuple[bool, tuple[str, ...]]:
    """Check every required SIGNED row id is durable. Returns (ok, missing)."""
    if persisted_ids is None or required_ids is None:
        raise MirrorError("persisted and required id sets are required")
    persisted = set(persisted_ids)
    missing = tuple(row_id for row_id in required_ids if row_id not in persisted)
    return (not missing, missing)


@dataclass
class TxFailedLatch:
    """Human-clear halt latch for a terminally failed on-chain send.

    ``engage`` sets the latch; only ``clear`` with a non-empty human
    ``operator`` removes it. No other method clears it, and no timer does.
    """

    _reason: str | None = field(default=None, init=False)
    _row_id: str | None = field(default=None, init=False)
    _engagements: int = field(default=0, init=False)

    def engage(self, reason: str, row_id: str) -> None:
        """Latch the halt. First engagement wins; repeats only count."""
        if not reason:
            raise MirrorError("latch reason must be non-empty")
        if not row_id:
            raise MirrorError("latch row id must be non-empty")
        self._engagements += 1
        if self._reason is None:
            self._reason = reason
            self._row_id = row_id

    @property
    def is_set(self) -> bool:
        """True once a failed send latches the halt, until a human clears it."""
        return self._reason is not None

    @property
    def reason(self) -> str | None:
        """The latched halt reason, or None when clear."""
        return self._reason

    @property
    def engagements(self) -> int:
        """How many times the latch was engaged (repeats never clear)."""
        return self._engagements

    def clear(self, *, operator: str) -> None:
        """Human-only clear: ``operator`` must name the clearing human."""
        if self._reason is None:
            raise MirrorError("no halt is latched")
        if not operator:
            raise HumanClearRequired(
                "halt clear needs an explicit human operator",
                row_id=self._row_id or "unknown",
            )
        self._reason = None
        self._row_id = None
