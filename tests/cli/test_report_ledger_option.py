"""SPE-41358: ``report --ledger`` reports on the paper record that exists.

The live-data paper desk (``live serve``) writes its ledger under
``var/live-serve/ledger.sqlite``, while ``report`` historically read only the
canonical ``var/ledger.sqlite`` -- so the accumulated paper record (the
observability surface Phase 19 / PumpMuse v5 Phase 5 reports on) could not be
reported on at all. ``--ledger PATH`` selects the ledger; the default is
unchanged, and the selected ledger is still opened read-only (mode=ro), so
reporting never creates or writes ledger files.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pumpgrok.cli import main
from pumpgrok.ledger.store import LedgerStore

DAY = "2026-10-20"
MINT = "So11111111111111111111111111111111111111112"
CID = "01J0000000000000000000000"


def _store_fill(ledger: Path) -> None:
    store = LedgerStore(ledger)
    try:
        store.append(
            ts_utc=DAY + "T10:00:00Z",
            source="paper",
            correlation_id=CID,
            idempotency_key="fill-buy",
            type="FillRecorded",
            payload={
                "source": "paper",
                "order_id": "ord-buy",
                "decision_id": "dec-buy",
                "side": "buy",
                "mint": MINT,
                "filled_lamports": 200_000_000,
                "filled_units": 1000,
                "filled_fraction": "1",
                "price_avg": "0.00005",
                "venue_fee_lamports": 2_000_000,
                "network_cost_lamports": 9_000,
                "cash_delta_lamports": -200_009_000,
            },
        )
    finally:
        store.close()


def test_daily_report_reads_the_selected_ledger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    workdir = tmp_path / "work"
    workdir.mkdir()
    ledger = tmp_path / "live-serve" / "ledger.sqlite"
    _store_fill(ledger)
    monkeypatch.chdir(workdir)
    code = main(["report", "--daily", "--day", DAY, "--ledger", str(ledger)])
    out = capsys.readouterr().out
    assert code == 0
    assert "# PumpGrok paper report - daily - " in out
    assert "trades (buys/sells): 1" in out
    # Reporting is read-only: no canonical ledger tree appears in the cwd.
    assert not (workdir / "var").exists()


def test_daily_report_default_ledger_is_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ledger = tmp_path / "live-serve" / "ledger.sqlite"
    _store_fill(ledger)
    monkeypatch.chdir(tmp_path)
    code = main(["report", "--daily", "--day", DAY])
    out = capsys.readouterr().out
    assert code == 0
    assert "# PumpGrok paper report - daily - " in out
    assert "trades (buys/sells): 0" in out


def test_weekly_report_reads_the_selected_ledger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    workdir = tmp_path / "work"
    workdir.mkdir()
    ledger = tmp_path / "live-serve" / "ledger.sqlite"
    _store_fill(ledger)
    monkeypatch.chdir(workdir)
    code = main(["report", "--weekly", "--week", DAY, "--ledger", str(ledger)])
    out = capsys.readouterr().out
    assert code == 0
    assert "# PumpGrok paper report - weekly - " in out
    assert not (workdir / "var").exists()
