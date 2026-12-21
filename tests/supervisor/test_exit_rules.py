"""A confirmed paper slippage refusal can be reconsidered, never sent twice."""

from pathlib import Path
from typing import Any

import pytest

from pumpgrok.config.settings import ExitsSettings
from pumpgrok.execution.paper_adapter.models import CurveSnapshot
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import FixtureClock
from pumpgrok.supervisor.exit_rules import ExitRules


class _Quote:
    async def curve(self, mint: str) -> CurveSnapshot:
        return CurveSnapshot(mint=mint, s_lamports=50, t_units=1, complete=False, source="rpc")


@pytest.mark.parametrize(
    ("status", "reason", "retry"),
    [
        ("rejected", "slippage_exceeded", True),
        ("rejected", "slippage_exceeded at CONFIRMING: moved", True),
        ("rejected", "risk_kill", False),
        ("unknown", "slippage_exceeded", False),
        ("partial", "", False),
        ("filled", "", False),
        ("timeout", "", False),
    ],
)
async def test_decide_again_after_only_confirmed_slippage(
    tmp_path: Path, status: str, reason: str, retry: bool
) -> None:
    store = LedgerStore(tmp_path / "paper.sqlite")
    clock = FixtureClock(1_700_000_000)
    mint = "A" * 32
    ticket = "SOL-20231114-001"
    calls = []

    async def place(m: str, t: str, units: int, rule: str) -> dict[str, Any]:
        calls.append((m, t, units, rule))
        if len(calls) > 1:
            return {"status": "filled", "reason": ""}
        if status == "timeout":
            raise TimeoutError
        return {"status": status, "reason": reason}

    try:
        store.append_batch(
            [
                {
                    "type": "PositionOpened",
                    "source": "paper",
                    "ts_utc": clock.utc_iso(),
                    "correlation_id": "test",
                    "idempotency_key": "open",
                    "payload": {
                        "mint": mint,
                        "source": "paper",
                        "price_entry": "100",
                        "token_units": 10,
                        "cost_basis_lamports": 1000,
                        "opened_ts_utc": clock.utc_iso(),
                        "ticket_id": ticket,
                    },
                }
            ]
        )
        rules = ExitRules(
            store=store, clock=clock, exits=ExitsSettings(), place_sell=place, curves=_Quote()
        )  # type: ignore[arg-type]
        for expected in [1, 2 if retry else 1, 2 if retry else 1]:
            await rules.check(clock.now())
            assert len(calls) == expected
            clock.advance_to(clock.now() + 5)
    finally:
        store.close()
