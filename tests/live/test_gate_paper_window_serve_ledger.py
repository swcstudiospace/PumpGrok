"""Gate rows 3/4 read the live-serve paper ledger, never the operator ledger.

Wave 0 finding (2026-12-11, re-verified at code level): ``_paper_window``
read ``root / PAPER_LEDGER_PATH`` - the operator ledger (``var/ledger.sqlite``,
a handful of operator-action rows) - so row 3's day count was the span since
a 2026-12-02 ConfigChanged and row 4 folded a ledger with zero closes, while
the desk's real paper record sat in ``var/live-serve/ledger.sqlite``. These
tests pin the corrected basis:

- window stats are computed from a serve-shaped ledger at SERVE_LEDGER_PATH;
- the operator ledger's contents never influence the result, in either
  direction (stuffed operator ledger cannot meet the rows; a thin serve
  ledger is not rescued by a rich operator ledger);
- an absent or unreadable serve ledger leaves both rows unmet, with the
  reason naming the serve path, and no exception escapes the gate;
- the read resolves through the shared SERVE_LEDGER_PATH constant;
- source=replay rows in the serve ledger still refuse both metrics (F-B1).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pumpgrok.execution.live import live_gate
from pumpgrok.execution.live.live_gate import LiveGate
from pumpgrok.ledger.paths import PAPER_LEDGER_PATH, SERVE_LEDGER_PATH
from pumpgrok.ledger.store import LedgerStore

MINT = "So11111111111111111111111111111111111111112"
CID = "01J0000000000000000000000000"
NOW = "2026-10-20T12:00:00Z"


def _append(store: LedgerStore, seq: int, type: str, payload: dict, ts: str) -> None:
    store.append(
        ts_utc=ts,
        source="paper",
        correlation_id=CID,
        idempotency_key=f"gate-{type}-{seq}",
        type=type,
        payload=payload,
    )


def _write_ledger(path: Path, *, closes: int, first_ts: str, pnl: int = 3000000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    store = LedgerStore(path)
    try:
        for seq in range(closes):
            _append(
                store,
                seq,
                "PositionClosed",
                {
                    "source": "paper",
                    "mint": MINT,
                    "price_exit": "0.00005800",
                    "proceeds_lamports": 203000000,
                    "realized_pnl_lamports": pnl,
                    "reason": "take_profit",
                },
                first_ts,
            )
        _append(
            store,
            closes,
            "MarkToMarket",
            {
                "source": "paper",
                "ts_source": "curve",
                "cash_lamports": 9000000000,
                "equity_lamports": 11500000000,
                "unrealized_lamports": 0,
            },
            "2026-10-20T12:00:00Z",
        )
    finally:
        store.close()


def _rows_by_id(root: Path) -> dict[str, live_gate.Precondition]:
    gate = LiveGate(mode="live", environ={"PUMPGROK_LIVE_ENABLE": "1"}, root=root)
    return {item.id: item for item in gate.evaluate(now=NOW)}


def test_window_stats_come_from_the_serve_ledger(tmp_path: Path) -> None:
    _write_ledger(tmp_path / SERVE_LEDGER_PATH, closes=55, first_ts="2026-08-01T10:00:00Z")
    by_id = _rows_by_id(tmp_path)
    assert by_id["min_paper_days"].met is True
    assert by_id["performance_thresholds"].met is True
    assert "closed 55" in by_id["performance_thresholds"].reason


def test_stuffed_operator_ledger_cannot_meet_the_rows(tmp_path: Path) -> None:
    # A rich paper history in the OPERATOR ledger (the old, wrong basis) and
    # no serve ledger at all: both rows stay unmet and name the serve path.
    _write_ledger(tmp_path / "var" / "ledger.sqlite", closes=55, first_ts="2026-08-01T10:00:00Z")
    by_id = _rows_by_id(tmp_path)
    assert by_id["min_paper_days"].met is False
    assert by_id["performance_thresholds"].met is False
    assert by_id["min_paper_days"].reason == f"no source=paper ledger at {SERVE_LEDGER_PATH}"


def test_operator_ledger_does_not_rescue_a_thin_serve_ledger(tmp_path: Path) -> None:
    _write_ledger(tmp_path / SERVE_LEDGER_PATH, closes=3, first_ts="2026-10-19T10:00:00Z")
    _write_ledger(tmp_path / "var" / "ledger.sqlite", closes=55, first_ts="2026-08-01T10:00:00Z")
    by_id = _rows_by_id(tmp_path)
    assert by_id["min_paper_days"].met is False
    assert by_id["performance_thresholds"].met is False
    # The counts in the reason are the serve ledger's, not the operator's.
    assert "closed 3" in by_id["performance_thresholds"].reason


def test_unreadable_serve_ledger_fails_closed(tmp_path: Path) -> None:
    target = tmp_path / SERVE_LEDGER_PATH
    target.parent.mkdir(parents=True)
    target.write_bytes(b"this is not a sqlite ledger")
    by_id = _rows_by_id(tmp_path)  # must not raise
    assert by_id["min_paper_days"].met is False
    assert by_id["performance_thresholds"].met is False
    assert by_id["min_paper_days"].reason == f"no source=paper ledger at {SERVE_LEDGER_PATH}"


def test_serve_ledger_without_paper_events_fails_closed(tmp_path: Path) -> None:
    target = tmp_path / SERVE_LEDGER_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    store = LedgerStore(target)
    store.close()
    by_id = _rows_by_id(tmp_path)
    assert by_id["min_paper_days"].met is False
    assert by_id["min_paper_days"].reason == f"no source=paper events in {SERVE_LEDGER_PATH}"


def test_paper_window_resolves_through_the_shared_constant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    alt = Path("alt") / "serve.sqlite"
    monkeypatch.setattr(live_gate, "SERVE_LEDGER_PATH", alt)
    (tmp_path / "alt").mkdir()
    store = LedgerStore(str(tmp_path / alt))
    store.close()

    _, reason, _, _ = live_gate._paper_window(tmp_path, NOW)

    # An empty ledger at the swapped path is read: the reason names that path and no other.
    assert reason == f"no source=paper events in {alt}"


def test_replay_rows_in_the_serve_ledger_still_refuse(tmp_path: Path) -> None:
    target = tmp_path / SERVE_LEDGER_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    store = LedgerStore(target)
    try:
        store.append(
            ts_utc="2026-08-01T10:00:00Z",
            source="replay",
            correlation_id=CID,
            idempotency_key="gate-replay-1",
            type="PositionClosed",
            payload={
                "source": "replay",
                "mint": MINT,
                "price_exit": "0.00005800",
                "proceeds_lamports": 203000000,
                "realized_pnl_lamports": 3000000,
                "reason": "take_profit",
            },
        )
    finally:
        store.close()
    by_id = _rows_by_id(tmp_path)
    assert by_id["min_paper_days"].met is False
    assert "replay ledger" in by_id["min_paper_days"].reason
    assert by_id["performance_thresholds"].met is False


def test_gate_module_uses_the_shared_serve_ledger_constant() -> None:
    assert live_gate.SERVE_LEDGER_PATH is SERVE_LEDGER_PATH
    # The operator-ledger constant stays imported for precondition 9.
    assert live_gate.PAPER_LEDGER_PATH is PAPER_LEDGER_PATH
