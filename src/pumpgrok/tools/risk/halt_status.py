"""risk.halt_status: combined halt view (TOOL-005).

Folds the daily-loss/drawdown halt events, the kill-switch causes and the
effective execution mode into one read-only view. Breaker state is Phase 4
(RiskEngine owns it); ``breaker_open`` is False until then.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any, Literal

from pydantic import Field

from pumpgrok.core.budget import utc_day
from pumpgrok.core.ids import Clock, ambient_correlation
from pumpgrok.core.side_effect import SideEffect
from pumpgrok.core.tool import Tool, ToolInput, ToolOutput, ToolSpec, tool
from pumpgrok.ledger.store import LedgerInconsistent, LedgerStore
from pumpgrok.risk.killswitch import env_engaged
from pumpgrok.tools._common import meta_now

__all__ = [
    "HALT_STATUS_SPEC",
    "HaltStatusIn",
    "HaltStatusOut",
    "build_halt_status_tool",
    "run_halt_status",
]


class HaltStatusIn(ToolInput):
    """No input: the view covers every halt cause."""


class HaltStatusOut(ToolOutput):
    """Halted iff any cause is active; ``reasons`` names the active causes."""

    halted: bool
    reasons: list[str] = Field(default_factory=list)
    kill_switch_active: bool = False
    drawdown_halt: bool = False
    daily_loss_halt: bool = False
    breaker_open: bool = False
    effective_mode: Literal["paper", "live"] = "paper"


HALT_STATUS_SPEC = ToolSpec(
    name="risk.halt_status",
    description=(
        "Combined halt view: daily-loss and drawdown halts, kill switch, "
        "breaker states and effective execution mode. Read only."
    ),
    input_model=HaltStatusIn,
    output_model=HaltStatusOut,
    side_effect=SideEffect.READ,
    timeout_s=5.0,
    rate_limit_key="ledger",
    backend="pumpgrok.ledger.store.LedgerStore",
)


def _killswitch_file_set(killswitch_path: Path | None) -> bool:
    return killswitch_path is not None and killswitch_path.is_file()


def _fold_halt_rows(events: list[dict[str, Any]], today: str) -> tuple[bool, str | None]:
    """Fold the HaltSet/HaltCleared rows into (active, reason).

    A ``daily_loss`` halt belongs to the UTC day it was set on: the
    first event of a strictly later day — or ``today`` itself, when no
    event has landed yet today — releases it, exactly as the ledger
    fold computes it (``ledger.reducer.roll_halt``). Every other halt
    reason stays latched until a ``HaltCleared`` row.
    """
    active = False
    reason: str | None = None
    set_day = ""
    for event in events:
        day = str(event.get("ts_utc", ""))[:10]
        if active and reason == "daily_loss" and set_day and day and set_day < day:
            active = False
            reason = None
            set_day = ""
        if event["type"] == "HaltSet":
            active = True
            reason = str(event["payload"].get("reason", "halted"))
            set_day = day
        elif event["type"] == "HaltCleared":
            active = False
            reason = None
            set_day = ""
    if active and reason == "daily_loss" and set_day and set_day < today:
        active = False
        reason = None
    return active, reason


async def run_halt_status(
    inp: HaltStatusIn,
    store: LedgerStore,
    killswitch_path: Path | None,
    clock: Clock,
    mode: Literal["paper", "live"] = "paper",
) -> dict[str, Any]:
    """Fold halt events and kill-switch causes into one view.

    The chain is verified first: a tampered ledger reports halted with a
    ``ledger_inconsistent`` reason instead of a confident ``halted: false``.
    """
    try:
        store.verify()
    except LedgerInconsistent:
        ambient = ambient_correlation()
        return HaltStatusOut.model_validate(
            {
                "halted": True,
                "reasons": ["ledger_inconsistent"],
                "kill_switch_active": False,
                "drawdown_halt": False,
                "daily_loss_halt": False,
                "breaker_open": False,
                "effective_mode": mode,
                "meta": meta_now(
                    "ledger",
                    inp.correlation_id or (str(ambient) if ambient else None),
                    clock,
                ),
            }
        ).model_dump()
    env_set = env_engaged(os.environ.get("PUMPGROK_KILLSWITCH"))
    file_set = await asyncio.to_thread(_killswitch_file_set, killswitch_path)
    events = store.read(limit=None)
    halt_active, halt_reason = _fold_halt_rows(events, utc_day(clock.now()))
    kill_active = env_set or file_set
    open_breakers: set[str] = set()
    for event in events:
        if event["type"] == "KillSwitchSet":
            kill_active = True
        elif event["type"] == "KillSwitchCleared":
            kill_active = env_set or file_set
        elif event["type"] == "BreakerTripped":
            open_breakers.add(str(event["payload"].get("breaker", "unknown")))
        elif event["type"] == "BreakerReset":
            open_breakers.discard(str(event["payload"].get("breaker", "unknown")))
    reasons: list[str] = []
    if kill_active:
        reasons.append("kill_switch")
    if halt_active and halt_reason:
        reasons.append(halt_reason)
    if open_breakers:
        reasons.append(f"breaker_open:{sorted(open_breakers)[0]}")
    ambient = ambient_correlation()
    return HaltStatusOut.model_validate(
        {
            "halted": kill_active or halt_active or bool(open_breakers),
            "reasons": reasons,
            "kill_switch_active": kill_active,
            "drawdown_halt": halt_reason == "drawdown",
            "daily_loss_halt": halt_reason == "daily_loss",
            "breaker_open": bool(open_breakers),
            "effective_mode": mode,
            "meta": meta_now(
                "ledger", inp.correlation_id or (str(ambient) if ambient else None), clock
            ),
        }
    ).model_dump()


def build_halt_status_tool(
    store: LedgerStore,
    killswitch_path: Path | None,
    clock: Clock,
    mode: Literal["paper", "live"] = "paper",
) -> Tool:
    """Bind ``risk.halt_status`` to one store, file path, clock and mode."""

    @tool(HALT_STATUS_SPEC)
    async def _halt_status(payload: HaltStatusIn) -> dict[str, Any]:
        return await run_halt_status(payload, store, killswitch_path, clock, mode)

    return _halt_status
