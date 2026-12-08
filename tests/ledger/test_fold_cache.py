"""IncrementalFold: staged folds equal the from-genesis fold at every stage.

The ledger is append-only and ``reduce`` is a pure sequential fold, so a
consumer that folds only the rows appended since its last fold must land
on exactly the state a full fold produces. These tests pin that identity
over interleaved appends and folds, a genesis-key change, and a ledger
that is recreated under a new store handle.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pumpgrok.ledger.fold_cache import IncrementalFold
from pumpgrok.ledger.reducer import initial_state, reduce
from pumpgrok.ledger.store import LedgerStore

MINT = "FoldCache1111111111111111111111111111111"


def _append(store: LedgerStore, seq: int, type: str, payload: dict) -> None:
    store.append(
        ts_utc=f"2026-01-0{1 + seq % 3}T00:00:00.000001Z",
        source="paper",
        correlation_id="01J0000000000000000000000",
        idempotency_key=f"fold-cache-{seq:06d}",
        type=type,
        payload=payload,
    )


def _note(seq: int) -> tuple[str, dict]:
    return (
        "JournalNote",
        {"source": "paper", "seat": "desk", "note_kind": "note", "text": f"n{seq}"},
    )


def _opened(seq: int) -> tuple[str, dict]:
    return (
        "PositionOpened",
        {
            "source": "paper",
            "mint": MINT,
            "price_entry": "2",
            "token_units": 40,
            "cost_basis_lamports": 8000,
            "opened_ts_utc": "2026-01-01T00:00:00Z",
            "ticket_id": f"ticket-{seq}",
        },
    )


def _full_fold(store: LedgerStore, *, equity: int = 1_000_000) -> object:
    state = initial_state(source="paper", initial_equity_lamports=equity, day_utc="")
    for event in store.read(limit=None):
        state = reduce(state, event)
    return state


def test_staged_fold_matches_full_fold_at_every_stage(tmp_path: Path) -> None:
    store = LedgerStore(tmp_path / "ledger.sqlite")
    cache = IncrementalFold()
    genesis = lambda: initial_state(  # noqa: E731
        source="paper", initial_equity_lamports=1_000_000, day_utc=""
    )
    rows = [_note(0), _opened(1), _note(2), _note(3), _opened(4), _note(5)]
    for seq, (type, payload) in enumerate(rows):
        _append(store, seq, type, payload)
        staged = cache.fold(store, genesis_key=("paper", 1_000_000), genesis=genesis)
        assert staged.model_dump(mode="json") == _full_fold(store).model_dump(mode="json")
    # A fold with nothing appended returns the identical state object value.
    again = cache.fold(store, genesis_key=("paper", 1_000_000), genesis=genesis)
    assert again.model_dump(mode="json") == _full_fold(store).model_dump(mode="json")
    store.close()


def test_genesis_key_change_refolds_from_genesis(tmp_path: Path) -> None:
    store = LedgerStore(tmp_path / "ledger.sqlite")
    cache = IncrementalFold()
    _append(store, 0, *_note(0))
    rich = cache.fold(
        store,
        genesis_key=("paper", 1_000_000),
        genesis=lambda: initial_state(
            source="paper", initial_equity_lamports=1_000_000, day_utc=""
        ),
    )
    poor = cache.fold(
        store,
        genesis_key=("paper", 500),
        genesis=lambda: initial_state(source="paper", initial_equity_lamports=500, day_utc=""),
    )
    assert rich.cash_lamports == 1_000_000
    assert poor.cash_lamports == 500
    assert poor.model_dump(mode="json") == _full_fold(store, equity=500).model_dump(mode="json")
    store.close()


def test_new_store_handle_refolds(tmp_path: Path) -> None:
    path = tmp_path / "ledger.sqlite"
    store = LedgerStore(path)
    cache = IncrementalFold()
    genesis = lambda: initial_state(  # noqa: E731
        source="paper", initial_equity_lamports=1_000_000, day_utc=""
    )
    _append(store, 0, *_note(0))
    first = cache.fold(store, genesis_key=("paper", 1_000_000), genesis=genesis)
    store.close()
    reopened = LedgerStore(path)
    _append(reopened, 1, *_opened(1))
    second = cache.fold(reopened, genesis_key=("paper", 1_000_000), genesis=genesis)
    assert first.seq == 1
    assert second.model_dump(mode="json") == _full_fold(reopened).model_dump(mode="json")
    reopened.close()
