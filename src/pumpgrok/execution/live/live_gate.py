"""The nine live preconditions, in order (paper-engine.md 7.2, R21, R31).

`LiveGate.evaluate()` reports every precondition, met or not; it never stops at the first
unmet one. `LiveGate.check()` returns the ids of the unmet ones, in order. The CLI runs the
gate whenever the effective mode is live and exits 3 before any other work.

Precondition 1 requires both effective mode live AND `[live] enabled = true`
(R21 amendment, D4); every overlay ships `enabled = false`, so an explicit
operator edit is needed before row 1 can hold.

Fail closed: preconditions 5 and 6 read the wallet allowlist and the notional cap
from the passed settings object when one is given, else from the caller kwargs.
Both default to empty or unset, so both report unmet. This release has
no confirmation verifier, no adapter implementation and no readable halt, kill-switch or
breaker state. Preconditions 7 to 9 therefore report unmet with the reason naming what is
missing. Precondition 8 is always unmet by design (no live adapter ships).
Preconditions 3 and 4 are computed on ledger events with source=paper only;
any source=replay row refuses the metrics (F-B1, R21).
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from pumpgrok.core.units import LAMPORTS_PER_SOL
from pumpgrok.ledger.paths import PAPER_LEDGER_PATH

MIN_PAPER_DAYS = 14
MIN_CLOSED_TRADES = 50
MIN_PROFIT_FACTOR = 1.2
MAX_DRAWDOWN_FRACTION = 0.15

PRECONDITION_IDS: tuple[str, ...] = (
    "mode_live",
    "live_enable_env",
    "min_paper_days",
    "performance_thresholds",
    "wallet_allowlist",
    "notional_cap",
    "confirmation_record",
    "adapter_registered",
    "no_active_stop",
)

#: Rows an exit sell checks (RSK-09 exit carve-out, criterion 7). Exits skip
#: the entry-only rows: paper history (3), performance (4), the arm/confirmation
#: record (7) and no_active_stop (9). Membership is pinned literally by
#: tests/live/test_gate_exit_rows.py: adding or dropping a row breaks the test.
EXIT_ROW_IDS: tuple[str, ...] = (
    "mode_live",
    "live_enable_env",
    "wallet_allowlist",
    "notional_cap",
    "adapter_registered",
)


@dataclass(frozen=True)
class Precondition:
    number: int
    id: str
    met: bool
    reason: str


class LiveGate:
    """Evaluates R21 against the effective mode, [live] enabled, the environment and the root."""

    def __init__(
        self,
        *,
        mode: str,
        environ: Mapping[str, str],
        root: Path,
        live_enabled: bool = False,
        wallet_allowlist: Sequence[str] = (),
        notional_cap_lamports: int | None = None,
        settings: Any | None = None,
        registry: Any | None = None,
        ledger: Any | None = None,
    ) -> None:
        if settings is not None:
            wallet_allowlist = tuple(settings.wallet.allowlist)
            notional_cap_lamports = settings.live.notional_cap_lamports
        self._mode = mode
        self._environ = environ
        self._root = root
        self._live_enabled = live_enabled
        self._wallet_allowlist = tuple(wallet_allowlist)
        self._notional_cap_lamports = notional_cap_lamports
        self._registry = registry
        self._ledger = ledger

    def evaluate(self, *, now: str) -> tuple[Precondition, ...]:
        """Evaluate every precondition as of ``now``.

        ``now`` is a YYYY-MM-DD date or an ISO-8601 timestamp (only the date
        part is used). The caller reads its injected Clock; the gate never
        reads wall time.
        """
        confirmation = self._root / "var" / "live_confirmation.json"
        mode_live = self._mode == "live"
        live_flag = self._live_enabled is True
        row1_met = mode_live and live_flag
        if row1_met:
            mode_reason = "effective mode is live and [live] enabled is true"
        elif mode_live:
            mode_reason = "effective mode is live but [live] enabled is not true"
        else:
            mode_reason = f"effective mode is {self._mode}"
        env_enabled = self._environ.get("PUMPGROK_LIVE_ENABLE", "").strip() == "1"
        days_met, days_reason, perf_met, perf_reason = _paper_window(self._root, now)
        rows: tuple[tuple[bool, str], ...] = (
            (row1_met, mode_reason),
            (
                env_enabled,
                "PUMPGROK_LIVE_ENABLE=1" if env_enabled else "PUMPGROK_LIVE_ENABLE is not 1",
            ),
            (days_met, days_reason),
            (perf_met, perf_reason),
            _allowlist_row(self._wallet_allowlist),
            _cap_row(self._notional_cap_lamports),
            (
                False,
                "var/live_confirmation.json missing"
                if not confirmation.exists()
                else "confirmation record verifier is not built in this release",
            ),
            self._adapter_row(),
            self._stop_row(),
        )
        return tuple(
            Precondition(number=index, id=name, met=met, reason=reason)
            for index, (name, (met, reason)) in enumerate(
                zip(PRECONDITION_IDS, rows, strict=True), start=1
            )
        )

    def check_entry(self, *, now: str) -> list[str]:
        """Ids of every unmet precondition for an entry, in R21 order.

        Entries need all nine rows (existing behavior; ``check()`` delegates here).
        """
        return [item.id for item in self.evaluate(now=now) if not item.met]

    def check_exit(self, *, now: str) -> list[str]:
        """Ids of the unmet exit rows, in R21 order. Empty means exits may proceed.

        Exits check only :data:`EXIT_ROW_IDS` (RSK-09): the entry-only rows
        (paper history, performance, confirmation/arm record, no_active_stop)
        never refuse an exit, even with a halt, kill, breaker or expired arm.
        """
        by_id = {item.id: item for item in self.evaluate(now=now)}
        return [row_id for row_id in EXIT_ROW_IDS if not by_id[row_id].met]

    def check(self, *, now: str) -> list[str]:
        """Ids of every unmet precondition, in R21 order. Empty means the gate is open."""
        return self.check_entry(now=now)

    def _adapter_row(self) -> tuple[bool, str]:
        """Precondition 8 through the closed registry (LIV-06, criterion 8).

        Met if and only if the registry holds exactly ``signer``. Any other
        content, an unreadable registry, or no registry at all stays unmet.
        """
        try:
            from pumpgrok.execution.live import registry as adapter_registry  # noqa: PLC0415 - lazy import keeps the adapter out of the default import graph (test_import_graph_no_live)

            registry = self._registry if self._registry is not None else adapter_registry
            names = tuple(registry.available())
            registered = registry.is_registered(adapter_registry.SIGNER_NAME)
            expected = (adapter_registry.SIGNER_NAME,)
        except Exception as exc:
            return (False, f"adapter registry unreadable: {type(exc).__name__}")
        if tuple(names) == expected and registered:
            return (True, f"adapter '{expected[0]}' registered through the closed registry")
        return (False, f"adapter registry holds {list(names)}; exactly ('signer',) required")

    def _stop_row(self) -> tuple[bool, str]:
        """Precondition 9 through the 18-01 stop_state reader (LIV-05).

        Read-only: the ledger is only ever read, the kill latch and env kill
        use the desk paths, and an unreadable ledger stays unmet (never raises).
        """
        from pumpgrok.ledger.stop_state import no_active_stop  # noqa: PLC0415 - lazy import keeps ledger out of the gate module import graph
        from pumpgrok.risk.killswitch import killswitch_file  # noqa: PLC0415 - lazy import keeps risk out of the gate module import graph

        report = no_active_stop(
            self._ledger,
            killswitch_path=killswitch_file(self._root / "var" / "desk"),
            env=self._environ,
        )
        return (report.met, report.reason)


def _allowlist_row(allowlist: tuple[str, ...]) -> tuple[bool, str]:
    """Precondition 5: at least one allowlisted public key."""
    count = len(allowlist)
    if count:
        return (True, f"wallet.allowlist lists {count} public key(s)")
    return (False, "wallet.allowlist is empty; no public key is allowlisted")


def _cap_row(cap: int | None) -> tuple[bool, str]:
    """Precondition 6: a notional cap in (0, 1 SOL]."""
    if cap is None:
        return (False, "live.notional_cap_lamports is not set")
    if 0 < cap <= LAMPORTS_PER_SOL:
        return (True, f"live.notional_cap_lamports is {cap} (ceiling 1 SOL)")
    return (False, "live.notional_cap_lamports must satisfy 0 < value <= 1 SOL")


def _paper_window(root: Path, now: str) -> tuple[bool, str, bool, str]:
    """Preconditions 3 and 4 from source=paper ledger events only.

    Read-only: guards the path and opens sqlite with ``mode=ro`` so the check
    never creates ``var/`` files. Any ``source=replay`` row refuses both
    metrics (a FixtureClock must never fabricate the paper window).
    """
    rows = _read_gate_rows(root / PAPER_LEDGER_PATH)
    if rows is None:
        reason = f"no source=paper ledger at {PAPER_LEDGER_PATH}"
        return (False, reason, False, reason)
    if any(source == "replay" for source, _, _, _ in rows):
        reason = "replay ledger: metrics refuse source=replay rows"
        return (False, reason, False, reason)
    paper = [(ts, type, payload) for source, ts, type, payload in rows if source == "paper"]
    if not paper:
        reason = f"no source=paper events in {PAPER_LEDGER_PATH}"
        return (False, reason, False, reason)
    return (*_paper_days(paper, now), *_paper_perf(paper))


def _read_gate_rows(ledger: Path) -> list[tuple[str, str, str, str]] | None:
    """Raw gate rows, or None when the ledger is absent or unreadable."""
    if not ledger.exists():
        return None
    try:
        uri = f"file:{ledger.resolve().as_posix()}?mode=ro"
        db = sqlite3.connect(uri, uri=True)
        try:
            return list(
                db.execute(
                    "SELECT source, ts_utc, type, payload_json FROM events ORDER BY seq ASC"
                ).fetchall()
            )
        finally:
            db.close()
    except sqlite3.Error:
        return None


def _paper_days(paper: list[tuple[str, str, str]], now: str) -> tuple[bool, str]:
    """Precondition 3: elapsed UTC days since the first source=paper event."""
    first_day = str(paper[0][0])[:10]
    today = str(now)[:10]
    span = datetime.strptime(today, "%Y-%m-%d") - datetime.strptime(first_day, "%Y-%m-%d")
    days = max(0, span.days)
    reason = f"{days} of {MIN_PAPER_DAYS} days on source=paper events"
    return (days >= MIN_PAPER_DAYS, reason)


def _paper_perf(paper: list[tuple[str, str, str]]) -> tuple[bool, str]:
    """Precondition 4: closed count, profit factor and drawdown on paper rows."""
    closed = 0
    gains = 0
    losses = 0
    peak = 0
    equity = 0
    for _, type, payload_json in paper:
        try:
            payload = json.loads(str(payload_json))
        except ValueError:
            continue
        closed, gains, losses, peak, equity = _fold_perf_row(
            type, payload, closed=closed, gains=gains, losses=losses, peak=peak, equity=equity
        )
    drawdown = (peak - equity) / peak if peak else 0.0
    profit_factor = gains / losses if losses else (float("inf") if gains else 0.0)
    met = (
        closed >= MIN_CLOSED_TRADES
        and profit_factor >= MIN_PROFIT_FACTOR
        and drawdown <= MAX_DRAWDOWN_FRACTION
    )
    reason = (
        f"closed {closed}, pf {profit_factor:.2f}, dd {drawdown * 100:.1f} % on source=paper events"
    )
    return (met, reason)


def _fold_perf_row(
    type: str,
    payload: dict[str, Any],
    *,
    closed: int,
    gains: int,
    losses: int,
    peak: int,
    equity: int,
) -> tuple[int, int, int, int, int]:
    """Fold one paper row into the performance accumulators."""
    if type == "PositionClosed":
        pnl = int(payload.get("realized_pnl_lamports", 0))
        return (closed + 1, gains + max(pnl, 0), losses - min(pnl, 0), peak, equity)
    if type == "MarkToMarket":
        equity = int(payload.get("equity_lamports", equity))
        return (closed, gains, losses, max(peak, equity), equity)
    return (closed, gains, losses, peak, equity)


def refusal_lines(preconditions: Sequence[Precondition]) -> list[str]:
    """The stderr block for a refused live start: one [x]/[ ] line per precondition."""
    unmet = [item for item in preconditions if not item.met]
    lines = [
        f"LIVE GATE: refusing to start in mode=live. {len(unmet)} of "
        f"{len(preconditions)} preconditions unmet:"
    ]
    for item in preconditions:
        mark = "x" if item.met else " "
        lines.append(f"  [{mark}] {item.number} {item.id} {item.reason}")
    lines.append("Fix every unmet line or run in mode=paper. No transaction was attempted.")
    return lines
