"""Read-only no_active_stop reader for the live gate (LIV-05, criterion 2).

Folds halt, kill-switch, breaker and strategy-kill rows from the ledger
through read calls only (:meth:`LedgerStore.read`, cf.
``strategy_state._read_journal``). No writes, no latch mutation, no fsync,
no timers.

Fail closed: an unreadable ledger (no store, a store whose read raises, a
non-list read result) yields an unmet report naming what is missing; this
module never raises past the caller. A corrupt stop row is treated as a
stop, never skipped silently.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

__all__ = [
    "STOP_ROW_TYPES",
    "StopReport",
    "fold_stop_events",
    "halt_reason",
    "kill_reason",
    "killed_strategy_names",
    "no_active_stop",
    "open_breaker_names",
]

#: Ledger row types this reader folds. Clears release the matching set, so the
#: last valid row per source wins.
STOP_ROW_TYPES: tuple[str, ...] = (
    "HaltSet",
    "HaltCleared",
    "KillSwitchSet",
    "KillSwitchCleared",
    "BreakerTripped",
    "BreakerReset",
    "StrategyKillSet",
    "StrategyKillCleared",
)


@dataclass(frozen=True)
class StopReport:
    """One no_active_stop verdict. ``met`` False refuses the live gate."""

    met: bool
    stopped: bool
    reason: str
    sources: tuple[str, ...]


def _payload(event: Mapping[str, Any]) -> dict[str, Any] | None:
    payload = event.get("payload")
    return dict(payload) if isinstance(payload, Mapping) else None


def _seq(event: Mapping[str, Any]) -> Any:
    return event.get("seq", "?")


def halt_reason(events: Iterable[Any], *, through_day: str = "") -> str | None:
    """Active halt reason, or None when no halt holds (last valid row wins).

    A ``daily_loss`` halt belongs to the UTC day it was set on: it reads
    as released once the folded rows reach a strictly later UTC day, or
    once ``through_day`` — the day the caller knows the ledger has
    reached — is strictly later than the set day. This mirrors the ledger
    fold (``ledger.reducer.roll_halt``). Rows without a readable day
    never release a halt, and every other halt reason stays latched
    until a ``HaltCleared`` row.
    """
    active: str | None = None
    set_day = ""
    for event in events:
        if not isinstance(event, Mapping):
            continue
        day = str(event.get("ts_utc", ""))[:10]
        if active == "daily_loss" and set_day and day and set_day < day:
            active = None
            set_day = ""
        kind = str(event.get("type", ""))
        if kind == "HaltSet":
            payload = _payload(event)
            if payload is None:
                return f"corrupt HaltSet row at seq {_seq(event)}"
            active = str(payload.get("reason") or payload.get("detail") or "halt set")
            set_day = day
        elif kind == "HaltCleared":
            if _payload(event) is None:
                return f"corrupt HaltCleared row at seq {_seq(event)}"
            active = None
            set_day = ""
    if active == "daily_loss" and set_day and through_day and set_day < through_day:
        active = None
    return active


def kill_reason(events: Iterable[Any]) -> str | None:
    """Active kill-switch reason, or None when cleared (last valid row wins)."""
    active: str | None = None
    for event in events:
        if not isinstance(event, Mapping):
            continue
        kind = str(event.get("type", ""))
        if kind == "KillSwitchSet":
            payload = _payload(event)
            if payload is None:
                return f"corrupt KillSwitchSet row at seq {_seq(event)}"
            active = str(payload.get("reason") or payload.get("origin") or "kill switch set")
        elif kind == "KillSwitchCleared":
            if _payload(event) is None:
                return f"corrupt KillSwitchCleared row at seq {_seq(event)}"
            active = None
    return active


def open_breaker_names(events: Iterable[Any]) -> tuple[str, ...]:
    """Breakers currently open, in first-tripped order (resets release)."""
    opened: dict[str, None] = {}
    for event in events:
        if not isinstance(event, Mapping):
            continue
        kind = str(event.get("type", ""))
        if kind == "BreakerTripped":
            payload = _payload(event)
            if payload is None:
                return (f"corrupt BreakerTripped row at seq {_seq(event)}",)
            opened.setdefault(str(payload.get("breaker", "unknown")))
        elif kind == "BreakerReset":
            payload = _payload(event)
            if payload is None:
                return (f"corrupt BreakerReset row at seq {_seq(event)}",)
            opened.pop(str(payload.get("breaker", "unknown")), None)
    return tuple(opened)


def _strategy_kill_set(
    killed: dict[str, None], event: Mapping[str, Any], strategy_id: str | None
) -> str | None:
    """Apply one StrategyKillSet row; a corrupt-row message, else None."""
    payload = _payload(event)
    if payload is None:
        return f"corrupt StrategyKillSet row at seq {_seq(event)}"
    name = str(payload.get("strategy_id") or "")
    if not name:
        return f"corrupt StrategyKillSet row at seq {_seq(event)}"
    if strategy_id is not None and name != strategy_id:
        return None
    killed.setdefault(name)
    return None


def _strategy_kill_cleared(
    killed: dict[str, None], event: Mapping[str, Any], strategy_id: str | None
) -> str | None:
    """Apply one StrategyKillCleared row; a corrupt-row message, else None."""
    payload = _payload(event)
    if payload is None:
        return f"corrupt StrategyKillCleared row at seq {_seq(event)}"
    name = str(payload.get("strategy_id", ""))
    if strategy_id is not None and name != strategy_id:
        return None
    killed.pop(name, None)
    return None


def killed_strategy_names(events: Iterable[Any], strategy_id: str | None = None) -> tuple[str, ...]:
    """Strategy ids currently killed (clears release)."""
    killed: dict[str, None] = {}
    for event in events:
        if not isinstance(event, Mapping):
            continue
        kind = str(event.get("type", ""))
        corrupt: str | None = None
        if kind == "StrategyKillSet":
            corrupt = _strategy_kill_set(killed, event, strategy_id)
        elif kind == "StrategyKillCleared":
            corrupt = _strategy_kill_cleared(killed, event, strategy_id)
        if corrupt is not None:
            return (corrupt,)
    if strategy_id is not None:
        return (strategy_id,) if strategy_id in killed else ()
    return tuple(killed)


def _as_list(events: Any) -> list[Mapping[str, Any]]:
    if isinstance(events, list):
        return [event for event in events if isinstance(event, Mapping)]
    return []


def _fold_halt(rows: list[Mapping[str, Any]], through_day: str = "") -> tuple[str, str] | None:
    """Halt source/detail pair, or None when no halt holds."""
    halted = halt_reason(rows, through_day=through_day)
    if halted is None:
        return None
    if halted.startswith("corrupt "):
        return ("corrupt", halted)
    return ("halt", f"halt active: {halted}")


def _fold_kill(rows: list[Mapping[str, Any]]) -> tuple[str, str] | None:
    """Kill-switch source/detail pair, or None when clear."""
    killed = kill_reason(rows)
    if killed is None:
        return None
    if killed.startswith("corrupt "):
        return ("corrupt", killed)
    return ("kill", f"kill switch active: {killed}")


def _fold_breakers(rows: list[Mapping[str, Any]]) -> list[tuple[str, str]]:
    """Breaker source/detail pairs in first-tripped order."""
    pairs: list[tuple[str, str]] = []
    for name in open_breaker_names(rows):
        if name.startswith("corrupt "):
            pairs.append(("corrupt", name))
        else:
            pairs.append((f"breaker:{name}", f"breaker open: {name}"))
    return pairs


def _fold_strategy_kills(
    rows: list[Mapping[str, Any]], strategy_id: str | None
) -> list[tuple[str, str]]:
    """Strategy-kill source/detail pairs."""
    pairs: list[tuple[str, str]] = []
    for name in killed_strategy_names(rows, strategy_id):
        if name.startswith("corrupt "):
            pairs.append(("corrupt", name))
        else:
            pairs.append((f"strategy-kill:{name}", f"strategy killed: {name}"))
    return pairs


def fold_stop_events(
    events: Iterable[Mapping[str, Any]] | None,
    *,
    strategy_id: str | None = None,
    through_day: str = "",
) -> StopReport:
    """Fold already-read rows into a verdict. Pure; never raises."""
    rows = _as_list(events)
    sources: list[str] = []
    details: list[str] = []

    halted = _fold_halt(rows, through_day)
    if halted is not None:
        sources.append(halted[0])
        details.append(halted[1])

    switched = _fold_kill(rows)
    if switched is not None:
        sources.append(switched[0])
        details.append(switched[1])

    for source, detail in _fold_breakers(rows) + _fold_strategy_kills(rows, strategy_id):
        sources.append(source)
        details.append(detail)

    if not sources:
        return StopReport(met=True, stopped=False, reason="no stop active", sources=())
    return StopReport(met=False, stopped=True, reason="; ".join(details), sources=tuple(sources))


def _latch_stop(killswitch_path: Path | str | None) -> StopReport | None:
    """The file latch engages even when the ledger is clean; None when clear."""
    if killswitch_path is None:
        return None
    path = Path(killswitch_path)
    try:
        present = path.is_file()
    except OSError as exc:
        return StopReport(
            met=False,
            stopped=True,
            reason=f"kill latch unreadable: {path} ({type(exc).__name__})",
            sources=("kill-latch",),
        )
    if not present:
        return None
    return StopReport(
        met=False,
        stopped=True,
        reason=f"kill latch present: {path}",
        sources=("kill-latch",),
    )


def _env_stop(env: Mapping[str, str] | None) -> StopReport | None:
    """The kill env value engages (same spelling as killswitch.env_engaged)."""
    if env is None:
        return None
    raw = env.get("PUMPGROK_KILLSWITCH")
    if raw is not None and raw.strip() not in ("", "0", "false"):
        return StopReport(
            met=False,
            stopped=True,
            reason="kill switch engaged via PUMPGROK_KILLSWITCH",
            sources=("kill-env",),
        )
    return None


def _ledger_day(store: Any) -> str:
    """UTC day of the ledger's newest row, or "" when it cannot be read.

    Lets a ``daily_loss`` halt set on an earlier day read as released
    even when no later stop row exists. Best-effort by design: a store
    that cannot answer (a read shim without ``count``, an empty ledger,
    a failed read) yields "", which never releases a halt.
    """
    try:
        count = store.count()
        if not count:
            return ""
        head = store.read(since_seq=int(count), limit=1)
    except (AttributeError, TypeError, sqlite3.Error):
        return ""
    if isinstance(head, list) and head and isinstance(head[0], Mapping):
        return str(head[0].get("ts_utc", ""))[:10]
    return ""


def no_active_stop(
    store: Any | None,
    *,
    strategy_id: str | None = None,
    killswitch_path: Path | str | None = None,
    env: Mapping[str, str] | None = None,
) -> StopReport:
    """The live-gate row 9 verdict, read-only. Never raises.

    ``store`` is only ever read via ``read()``. ``killswitch_path`` and
    ``env`` add the file-latch and env kill sources without mutating them;
    both default to unchecked so ledger-only callers stay deterministic.
    ``strategy_id`` narrows the strategy-kill fold to one strategy.
    """
    for extra in (_env_stop(env), _latch_stop(killswitch_path)):
        if extra is not None:
            return extra
    if store is None:
        return StopReport(
            met=False,
            stopped=True,
            reason="ledger unreadable: no ledger store configured",
            sources=("ledger",),
        )
    try:
        events = store.read(types=list(STOP_ROW_TYPES), limit=None)
    except Exception as exc:
        return StopReport(
            met=False,
            stopped=True,
            reason=f"ledger unreadable: {type(exc).__name__}",
            sources=("ledger",),
        )
    if not isinstance(events, list):
        return StopReport(
            met=False,
            stopped=True,
            reason="ledger unreadable: read did not return a row list",
            sources=("ledger",),
        )
    return fold_stop_events(events, strategy_id=strategy_id, through_day=_ledger_day(store))
