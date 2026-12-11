"""The nine live preconditions, in order (paper-engine.md 7.2, R21, R31).

`LiveGate.evaluate()` reports every precondition, met or not; it never stops at the first
unmet one. `LiveGate.check()` returns the ids of the unmet ones, in order. The CLI runs the
gate whenever the effective mode is live and exits 3 before any other work.

Precondition 1 requires both effective mode live AND `[live] enabled = true`
(R21 amendment, D4); every overlay ships `enabled = false`, so an explicit
operator edit is needed before row 1 can hold.

Fail closed: preconditions 5 and 6 read the wallet allowlist and the notional cap
from the passed settings object when one is given, else from the caller kwargs.
Both default to empty or unset, so both report unmet. Precondition 7 verifies the
human confirmation record (HMAC binding, config hash, expiry) and stays unmet
when ``PUMPGROK_CONFIRMATION_KEY`` is unavailable to the gate. Precondition 9
folds halt, kill-switch and breaker state through the read-only
``ledger.stop_state`` reader (an injected store, or the root paper ledger
file) and stays unmet when that state is unreadable. Precondition 8 resolves
through the closed live registry and holds only when it names exactly
``signer``.
Preconditions 3 and 4 are computed on ledger events with source=paper only;
any source=replay row refuses the metrics (F-B1, R21). The events are read
from the live-serve paper ledger (``SERVE_LEDGER_PATH``,
``var/live-serve/ledger.sqlite``) - the desk's actual paper record. The
operator ledger at ``PAPER_LEDGER_PATH`` holds operator actions, not trading
evidence, and never feeds the paper window; precondition 9 still reads it
for stop state.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pumpgrok.core.idempotency import canonical_json
from pumpgrok.core.units import LAMPORTS_PER_SOL
from pumpgrok.ledger.paths import DESK_DATA_DIR, PAPER_LEDGER_PATH, SERVE_LEDGER_PATH
from pumpgrok.ledger.stop_state import STOP_ROW_TYPES, no_active_stop

#: Reason kept verbatim for precondition 9 when a ledger file is present but
#: unreadable (pinned by tests/live/test_gate_rows79.py). With no ledger at
#: all the row reports the stop_state reader's no-store reason instead.
STOP_UNREADABLE = "halt, kill switch and breaker state are not readable in this release"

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
        self._settings = settings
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
            self._confirmation_row(confirmation, now=now),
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
        """Precondition 9: halt, kill-switch and breaker state, read-only.

        Hybrid reader: an injected ledger store goes through the 18-01
        ``stop_state`` reader directly (LIV-05); without one, the root
        paper ledger file is folded through the same reader over a
        ``read()`` shim (:func:`_stop_row_from_ledger_file`). The ledger
        is only ever read, the kill latch and env kill use the desk
        paths, and an unreadable state stays unmet (never raises).
        """
        if self._ledger is not None:
            from pumpgrok.risk.killswitch import killswitch_file  # noqa: PLC0415 - lazy import keeps risk out of the gate module import graph

            report = no_active_stop(
                self._ledger,
                killswitch_path=killswitch_file(self._root / "var" / "desk"),
                env=self._environ,
            )
            return (report.met, report.reason)
        return _stop_row_from_ledger_file(self._root, self._environ)

    def _confirmation_row(self, path: Path, *, now: str) -> tuple[bool, str]:
        """Precondition 7: verify the human confirmation record (paper-engine 7.3).

        Mirrors the writer in ``cli/verbs_ops._live_confirm`` exactly: the
        signature is HMAC-SHA256 over ``canonical_json(body)`` keyed by
        ``PUMPGROK_CONFIRMATION_KEY``, and the body binds the record to the
        current settings via ``config_hash``. Fail closed on every defect;
        without the key in the gate's environment the row can never be met.
        """
        problem, body = self._verified_body(path)
        if problem is None and body is not None:
            problem = self._confirmation_problem(body, now=now)
        if problem is not None or body is None:
            return (False, problem or "confirmation record could not be verified")
        return (
            True,
            "confirmation record verified: "
            f"by {body['confirmed_by']}, cap {body['notional_cap_lamports']} lamports, "
            f"expires {body['expires_at']}",
        )

    def _verified_body(self, path: Path) -> tuple[str | None, dict[str, Any] | None]:
        """Load the record and verify its HMAC; a problem string, or the body."""
        problem: str | None = None
        body: dict[str, Any] | None = None
        record: Any = None
        key = self._environ.get("PUMPGROK_CONFIRMATION_KEY", "")
        if not path.exists():
            problem = "var/live_confirmation.json missing"
        elif not key:
            problem = (
                "confirmation record present but PUMPGROK_CONFIRMATION_KEY is not "
                "available to the gate; signature cannot be verified"
            )
        if problem is None:
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                problem = f"confirmation record unreadable: {type(exc).__name__}"
        if problem is None and not isinstance(record, dict):
            problem = "confirmation record is not a JSON object"
        if problem is None and isinstance(record, dict):
            signature = record.get("signature")
            if not isinstance(signature, str) or not signature:
                problem = "confirmation record carries no signature"
            else:
                body = {name: value for name, value in record.items() if name != "signature"}
                problem = _signature_problem(key, body, signature)
                if problem is not None:
                    body = None
        return (problem, body)

    def _confirmation_problem(self, body: dict[str, Any], *, now: str) -> str | None:
        """First field problem on an HMAC-verified confirmation body, else None."""
        by = body.get("confirmed_by")
        cap = body.get("notional_cap_lamports")
        expires_raw = body.get("expires_at")
        expires = _parse_ts(expires_raw) if isinstance(expires_raw, str) else None
        now_dt = _parse_ts(now)
        problem: str | None = None
        if (
            not isinstance(by, str)
            or not by.startswith("human:")
            or not by.removeprefix("human:").strip()
            or by.removeprefix("human:").strip().startswith("bot-")
        ):
            problem = "confirmation record confirmed_by is not a human attribution"
        elif not isinstance(cap, int) or isinstance(cap, bool) or not 0 < cap <= LAMPORTS_PER_SOL:
            problem = "confirmation record notional_cap_lamports must satisfy 0 < cap <= 1 SOL"
        elif self._notional_cap_lamports is not None and cap > self._notional_cap_lamports:
            problem = "confirmation record cap exceeds live.notional_cap_lamports"
        elif self._settings is None:
            problem = "confirmation record cannot be checked against settings: none passed"
        elif body.get("config_hash") != self._config_digest():
            problem = "confirmation record config_hash does not match current settings"
        elif expires is None:
            problem = "confirmation record expires_at is missing or unparsable"
        elif now_dt is None:
            problem = "gate clock value is unparsable; expiry cannot be checked"
        elif expires <= now_dt:
            problem = f"confirmation record expired at {expires_raw}"
        return problem

    def _config_digest(self) -> str:
        """The writer's config hash for the gate's settings (settings is set)."""
        settings = self._settings
        if settings is None:  # pragma: no cover - guarded by the caller
            return ""
        return hashlib.sha256(
            canonical_json(_jsonable(settings.model_dump(mode="json"))).encode("utf-8")
        ).hexdigest()


def _signature_problem(key: str, body: dict[str, Any], signature: str) -> str | None:
    """Verify the writer's HMAC over ``canonical_json(body)``; a problem or None."""
    try:
        expected = hmac.new(
            key.encode("utf-8"), canonical_json(body).encode("utf-8"), hashlib.sha256
        ).digest()
        actual = base64.b64decode(signature.encode("ascii"), validate=True)
    except (TypeError, ValueError, binascii.Error) as exc:
        return f"confirmation record signature is malformed: {type(exc).__name__}"
    if not hmac.compare_digest(actual, expected):
        return "confirmation record signature does not verify"
    return None


def _jsonable(value: Any) -> Any:
    """Mirror of ``cli/validators._jsonable`` (kept local: no cli import cycle).

    Coerces a settings dump to canonical_json input: floats become repr strings.
    """
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _parse_ts(raw: str) -> datetime | None:
    """Parse an ISO-8601 UTC timestamp or a bare YYYY-MM-DD date (as midnight UTC)."""
    text = raw.strip()
    try:
        if "T" in text:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                return None
            return parsed.astimezone(UTC)
        return datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=UTC)
    except ValueError:
        return None


class _RowStore:
    """``read()`` shim over gate rows already fetched read-only from sqlite.

    Lets the gate reuse ``ledger.stop_state.no_active_stop`` (which reads via
    ``store.read(types=..., limit=...)``) without opening a second connection.
    """

    def __init__(self, events: list[dict[str, Any]]) -> None:
        self._events = events

    def read(self, *, types: list[str], limit: int | None = None) -> list[dict[str, Any]]:
        rows = [event for event in self._events if event["type"] in types]
        return rows if limit is None else rows[:limit]


def _stop_row_from_ledger_file(root: Path, environ: Mapping[str, str]) -> tuple[bool, str]:
    """Precondition 9 over the root paper ledger file, read-only.

    Folds the ledger's stop rows through ``ledger.stop_state.no_active_stop``
    together with the ``var/desk/KILLSWITCH`` latch and the
    ``PUMPGROK_KILLSWITCH`` env source. With no ledger file at all the row
    defers to the reader's no-store verdict (the reason the wallet-cap
    safety test pins); a present-but-unreadable file keeps
    ``STOP_UNREADABLE``; a readable ledger reports the precise stop or
    the all-clear.
    """
    ledger_path = root / PAPER_LEDGER_PATH
    rows = _read_gate_rows(ledger_path)
    if rows is None:
        if not ledger_path.exists():
            report = no_active_stop(
                None,
                killswitch_path=root / DESK_DATA_DIR / "KILLSWITCH",
                env=environ,
            )
            return (report.met, report.reason)
        return (False, STOP_UNREADABLE)
    events: list[dict[str, Any]] = []
    for seq, (_source, _ts, type, payload_json) in enumerate(rows):
        if type not in STOP_ROW_TYPES:
            continue
        try:
            payload = json.loads(str(payload_json))
        except ValueError:
            payload = None
        events.append(
            {"seq": seq, "type": type, "payload": payload if isinstance(payload, dict) else None}
        )
    report = no_active_stop(
        _RowStore(events),
        killswitch_path=root / DESK_DATA_DIR / "KILLSWITCH",
        env=environ,
    )
    if report.met:
        return (True, "no active stop: halt, kill switch and breakers readable and clear")
    return (False, report.reason)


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

    The evidence is the live-serve paper ledger (``SERVE_LEDGER_PATH``):
    the paper window is the desk's live-data paper record, so the operator
    ledger's rows never enter it. Failing closed: an absent or unreadable
    serve ledger leaves both rows unmet with the reason naming the serve
    path, and no exception escapes the gate.

    Read-only: guards the path and opens sqlite with ``mode=ro`` so the check
    never creates ``var/`` files. Any ``source=replay`` row refuses both
    metrics (a FixtureClock must never fabricate the paper window).
    """
    rows = _read_gate_rows(root / SERVE_LEDGER_PATH)
    if rows is None:
        reason = f"no source=paper ledger at {SERVE_LEDGER_PATH}"
        return (False, reason, False, reason)
    if any(source == "replay" for source, _, _, _ in rows):
        reason = "replay ledger: metrics refuse source=replay rows"
        return (False, reason, False, reason)
    paper = [(ts, type, payload) for source, ts, type, payload in rows if source == "paper"]
    if not paper:
        reason = f"no source=paper events in {SERVE_LEDGER_PATH}"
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
