"""Chain reconciliation for non-terminal orders, explicit trigger only (LIV-09).

``reconcile`` resolves SIGNED-but-unconfirmed rows to terminal outcomes from
chain state: a chain-confirmed ref marks the row confirmed, a chain-failed
ref marks it failed, and a ref the chain does not know stays pending. Rows
that are already terminal are never touched, and nothing here sends: there
are no timers, no sleeps, and no polling loops. ``recover`` replays the
durable store after a restart through the same path, so recovery can settle
at most once and never resends a terminal frame.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from desk_signer.store import SignedStore
from pumpgrok.core.errors import PumpgrokError
from pumpgrok.core.signer_protocol import SendOutcome


class ReconcileError(PumpgrokError):
    """Reconcile saw the durable store move backwards; settlement refused."""

    code = "reconcile_failed"

class ChainView(Protocol):
    """Chain state read for reconcile: terminal outcome per ref, if known."""

    def status_of(self, ref: str) -> SendOutcome | None:
        """Terminal outcome for one ref, or None when the chain is silent."""
        ...


@dataclass(frozen=True)
class ReconcileReport:
    """What one reconcile pass settled; sends never happen here."""

    confirmed: tuple[str, ...] = ()
    failed: tuple[str, ...] = ()
    still_pending: tuple[str, ...] = ()


def reconcile(store: SignedStore, chain: ChainView) -> ReconcileReport:
    """Settle pending rows from chain state; unknown refs stay pending."""
    confirmed: list[str] = []
    failed: list[str] = []
    still_pending: list[str] = []
    for row in store.pending():
        if not row.ref:
            still_pending.append(row.frame_id)
            continue
        outcome = chain.status_of(row.ref)
        if outcome is None:
            still_pending.append(row.frame_id)
        elif outcome is SendOutcome.CONFIRMED:
            store.mark_settled(row.frame_id, SendOutcome.CONFIRMED, row.ref)
            confirmed.append(row.frame_id)
        elif outcome is SendOutcome.FAILED:
            store.mark_settled(row.frame_id, SendOutcome.FAILED, row.ref)
            failed.append(row.frame_id)
        else:
            still_pending.append(row.frame_id)
    return ReconcileReport(
        confirmed=tuple(confirmed), failed=tuple(failed), still_pending=tuple(still_pending)
    )


def recover(store: SignedStore, chain: ChainView) -> ReconcileReport:
    """Restart recovery: replay the durable store without resending anything.

    The caller builds a fresh ``SignedStore`` on the same path (which reloads
    every fsynced row), then runs this: pending rows settle from chain state
    exactly like an explicit reconcile. Terminal rows are never resent
    because this path holds no send call at all, and settlement only moves
    forward because rows are append-only.
    """
    before = {row.frame_id for row in store.pending()}
    report = reconcile(store, chain)
    after = {row.frame_id for row in store.pending()}
    if not after <= before:
        raise ReconcileError("recovery grew the pending set; settlement refused")
    return report
