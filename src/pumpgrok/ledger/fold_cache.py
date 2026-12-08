"""Incremental ledger fold: fold only the rows appended since the last fold.

The ledger is append-only and ``reduce`` is a pure sequential fold, so the
state after N rows folded with the rows N+1..M appended is exactly the state
a from-genesis fold of all M rows produces. Callers that re-fold the whole
ledger on every cycle (risk halts, paper-adapter reads, exit-book syncs)
turn a timeline of T ticks over a ledger of L rows into O(T x L) reducer
steps; caching the folded state per store and folding only the tail makes
each re-fold O(new rows) with byte-identical results.

One cache serves one consumer: it is keyed by the store object it first
folds and by a caller-supplied genesis key covering every input of the
genesis state (source, initial equity, genesis day). A different store, a
changed genesis key, or a ledger whose row count moved backwards (the file
was recreated under the handle) restarts the fold from genesis. The cached
state is returned as-is; it is a frozen model and callers must derive with
``model_copy`` instead of mutating it, exactly as a fresh fold's result
could be shared.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable

from pumpgrok.ledger.deposit_reader import position_deposits_by_seq
from pumpgrok.ledger.reducer import LedgerState, reduce
from pumpgrok.ledger.store import LedgerStore

__all__ = ["IncrementalFold"]


class IncrementalFold:
    """A per-consumer incremental fold over one ledger store."""

    def __init__(self) -> None:
        self._store: LedgerStore | None = None
        self._genesis_key: Hashable = None
        self._state: LedgerState | None = None
        self._seq: int = 0

    def fold(
        self,
        store: LedgerStore,
        *,
        genesis_key: Hashable,
        genesis: Callable[[], LedgerState],
    ) -> LedgerState:
        """Folded state of ``store``; folds only rows past the cached seq.

        ``genesis`` builds the genesis state and runs only on a cold cache:
        first use, a different store, a changed ``genesis_key``, or a ledger
        that shrank under the handle. ``genesis_key`` must cover every input
        the genesis state depends on, so two different geneses never share a
        cached fold.
        """
        count = store.count()
        if (
            self._store is not store
            or self._genesis_key != genesis_key
            or self._state is None
            or count < self._seq
        ):
            self._store = store
            self._genesis_key = genesis_key
            self._state = genesis()
            self._seq = 0
        if count > self._seq:
            deposits = position_deposits_by_seq(store)
            state = self._state
            for event in store.read(since_seq=self._seq + 1, limit=None):
                state = reduce(state, event, deposits)
                self._seq = int(event["seq"])
            self._state = state
        return self._state
