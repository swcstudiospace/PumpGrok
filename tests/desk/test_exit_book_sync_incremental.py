"""LedgerExitBook.sync: incremental syncs equal a fresh book's sync.

``sync`` folds only the rows appended since the previous sync (the ledger
is append-only and the fold is sequential). After every append, a book
that has synced all along must hold exactly the positions, tickets and
strategy-pending set a brand-new book syncing the same ledger holds.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from pumpgrok.config.settings import ExitsSettings
from pumpgrok.ledger.store import LedgerStore, recreate_ledger_db
from pumpgrok.replay.clock import FixtureClock, format_ts_utc
from pumpgrok.supervisor.exit_rules import LedgerExitBook

MINT = "SyncMint11111111111111111111111111111111111"
START = 1_700_000_000.0
ENTRY = Decimal("100")

CFG = ExitsSettings(
    stop_loss_pct=30.0,
    take_profit_pct=120.0,
    trailing_stop_pct=35.0,
    max_hold_seconds=3600.0,
    stop_loss_poll_seconds=15.0,
)


def _store(tmp_path: Path) -> LedgerStore:
    path = tmp_path / "sync.sqlite"
    recreate_ledger_db(path)
    store = LedgerStore(str(path))
    store.set_meta("initial_equity_lamports", "1000000")
    store.set_meta("source", "paper")
    return store


def _append(store: LedgerStore, clock: FixtureClock, key: str, type: str, payload: dict) -> None:
    store.append(
        ts_utc=format_ts_utc(clock.now()),
        source="paper",
        correlation_id="test",
        idempotency_key=key,
        type=type,
        payload=payload,
    )


def _open(store: LedgerStore, clock: FixtureClock) -> None:
    _append(
        store,
        clock,
        "open|1",
        "PositionOpened",
        {
            "source": "paper",
            "mint": MINT,
            "price_entry": str(ENTRY),
            "token_units": 10,
            "cost_basis_lamports": 1000,
            "opened_ts_utc": format_ts_utc(clock.now()),
            "ticket_id": "tick-1",
        },
    )


def _mark(store: LedgerStore, clock: FixtureClock, spot: str, key: str) -> None:
    mtm = 10 * int(spot)
    _append(
        store,
        clock,
        f"mtm|{key}",
        "MarkToMarket",
        {
            "source": "paper",
            "ts_source": format_ts_utc(clock.now()),
            "cash_lamports": 0,
            "equity_lamports": mtm,
            "unrealized_lamports": mtm - 1000,
            "prices_json": json.dumps(
                {
                    MINT: {
                        "mtm_lamports": mtm,
                        "venue_fee_lamports": 0,
                        "spot": spot,
                        "source": "curve",
                        "ts_utc": format_ts_utc(clock.now()),
                    }
                }
            ),
        },
    )


def _snapshot(book: LedgerExitBook) -> dict:
    return {
        mint: (pos.entry_price, pos.peak_price, pos.token_amount, pos.opened_at)
        for mint, pos in book.positions.items()
    }


def test_incremental_sync_matches_fresh_sync_after_each_append(tmp_path: Path) -> None:
    clock = FixtureClock(start=START)
    store = _store(tmp_path)
    try:
        incremental = LedgerExitBook(CFG)
        incremental.sync(store)
        _open(store, clock)
        clock.advance_to(START + 60)
        for step, spot in enumerate(("110", "130", "120")):
            _mark(store, clock, spot, str(step))
            incremental.sync(store)
            fresh = LedgerExitBook(CFG)
            fresh.sync(store)
            assert _snapshot(incremental) == _snapshot(fresh)
            assert incremental._tickets == fresh._tickets
            assert incremental._strategy_pending == fresh._strategy_pending
            clock.advance_to(clock.now() + 60)
        # A repeat sync with nothing appended changes nothing.
        before = _snapshot(incremental)
        incremental.sync(store)
        assert _snapshot(incremental) == before
    finally:
        store.close()
