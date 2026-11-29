"""Gate rows 7 and 9: confirmation verifier and readable stop state (Slice 2).

Row 7 mirrors the ``live confirm`` writer (cli/verbs_ops.py): HMAC-SHA256 over
``canonical_json(body)`` keyed by ``PUMPGROK_CONFIRMATION_KEY``, bound to the
settings config hash, with a human ``confirmed_by``, a cap in (0, 1 SOL] and
an expiry. Row 9 folds halt / kill-switch / breaker rows from the paper
ledger through ``ledger.stop_state.no_active_stop`` plus the KILLSWITCH
latch. Everything fail-closed; the key below is a throwaway test placeholder,
never a real credential.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from pathlib import Path
from typing import Any

from pumpgrok.cli.validators import _jsonable
from pumpgrok.config.settings import Settings
from pumpgrok.core.idempotency import canonical_json
from pumpgrok.execution.live.live_gate import STOP_UNREADABLE, LiveGate
from pumpgrok.ledger.store import LedgerStore

NOW = "2026-10-20T12:00:00Z"
KEY = "slice2-throwaway-test-key"  # pragma: allowlist secret: test placeholder, not a credential
CAP = 500_000_000


def _settings() -> Settings:
    return Settings(mode="live", live={"notional_cap_lamports": CAP})


def _body(settings: Settings, **overrides: Any) -> dict[str, Any]:
    digest = hashlib.sha256(
        canonical_json(_jsonable(settings.model_dump(mode="json"))).encode("utf-8")
    ).hexdigest()
    body: dict[str, Any] = {
        "ledger_id": "none",
        "config_hash": digest,
        "confirmed_by": "human:alice",
        "confirmed_at": "2026-10-20T00:00:00Z",
        "expires_at": "2026-10-21T00:00:00Z",
        "notional_cap_lamports": 100_000_000,
        "wallet_allowlist_sha256": hashlib.sha256(b"[]").hexdigest(),
        "statement": (
            "I confirm live trading with the listed wallet and cap. "
            "I have read SECURITY.md and RISK_POLICY.md."
        ),
    }
    body.update(overrides)
    return body


def _write_record(root: Path, body: dict[str, Any], key: str = KEY) -> None:
    signature = hmac.new(key.encode("utf-8"), canonical_json(body).encode("utf-8"), hashlib.sha256)
    record = dict(body)
    record["signature"] = base64.b64encode(signature.digest()).decode("ascii")
    target = root / "var" / "live_confirmation.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _gate(root: Path, settings: Settings, environ: dict[str, str]) -> dict[str, Any]:
    gate = LiveGate(mode="live", environ=environ, root=root, settings=settings)
    return {item.id: item for item in gate.evaluate(now=NOW)}


def _keyed() -> dict[str, str]:
    return {"PUMPGROK_CONFIRMATION_KEY": KEY}


# --- Row 7: confirmation_record -------------------------------------------


def test_valid_fresh_confirmation_meets_row_7(tmp_path: Path) -> None:
    settings = _settings()
    _write_record(tmp_path, _body(settings))
    row = _gate(tmp_path, settings, _keyed())["confirmation_record"]
    assert row.met is True
    assert "human:alice" in row.reason


def test_expired_confirmation_unmets_row_7(tmp_path: Path) -> None:
    settings = _settings()
    _write_record(tmp_path, _body(settings, expires_at="2026-10-20T11:00:00Z"))
    row = _gate(tmp_path, settings, _keyed())["confirmation_record"]
    assert row.met is False
    assert "expired" in row.reason


def test_config_hash_mismatch_unmets_row_7(tmp_path: Path) -> None:
    settings = _settings()
    _write_record(tmp_path, _body(settings, config_hash="0" * 64))
    row = _gate(tmp_path, settings, _keyed())["confirmation_record"]
    assert row.met is False
    assert "config_hash" in row.reason


def test_missing_key_unmets_row_7(tmp_path: Path) -> None:
    settings = _settings()
    _write_record(tmp_path, _body(settings))
    row = _gate(tmp_path, settings, {})["confirmation_record"]
    assert row.met is False
    assert "PUMPGROK_CONFIRMATION_KEY" in row.reason


def test_wrong_key_signature_unmets_row_7(tmp_path: Path) -> None:
    settings = _settings()
    _write_record(tmp_path, _body(settings), key="a-different-throwaway-key")
    row = _gate(tmp_path, settings, _keyed())["confirmation_record"]
    assert row.met is False
    assert "signature does not verify" in row.reason


def test_record_cap_above_settings_cap_unmets_row_7(tmp_path: Path) -> None:
    settings = _settings()
    _write_record(tmp_path, _body(settings, notional_cap_lamports=900_000_000))
    row = _gate(tmp_path, settings, _keyed())["confirmation_record"]
    assert row.met is False
    assert "exceeds" in row.reason


def test_missing_record_unmets_row_7(tmp_path: Path) -> None:
    row = _gate(tmp_path, _settings(), _keyed())["confirmation_record"]
    assert row.met is False
    assert row.reason == "var/live_confirmation.json missing"


# --- Row 9: no_active_stop -------------------------------------------------

_TS = "2026-10-01T00:00:00Z"


def _ledger(root: Path, rows: list[tuple[str, dict[str, Any]]]) -> None:
    store = LedgerStore(root / "var" / "ledger.sqlite")
    try:
        for index, (type, payload) in enumerate(rows):
            store.append(
                ts_utc=_TS,
                source="paper",
                correlation_id=f"rows79-{index}",
                idempotency_key=f"rows79|{index}",
                type=type,
                payload=payload,
            )
    finally:
        store.close()


def _halt(reason: str = "manual") -> dict[str, Any]:
    return {
        "source": "paper",
        "reason": reason,
        "detail": "test halt",
        "equity_lamports": 1_000_000,
        "day_start_equity_lamports": 1_000_000,
    }


def _halt_cleared() -> dict[str, Any]:
    return {
        "source": "paper",
        "reason": "test over",
        "cleared_by": "human:alice",
        "approval_id": "appr-1",
        "note": "",
    }


def _row9(root: Path) -> Any:
    gate = LiveGate(mode="live", environ={}, root=root)
    return {item.id: item for item in gate.evaluate(now=NOW)}["no_active_stop"]


def test_halt_active_unmets_row_9(tmp_path: Path) -> None:
    _ledger(tmp_path, [("HaltSet", _halt())])
    row = _row9(tmp_path)
    assert row.met is False
    assert "halt active" in row.reason


def test_cleared_halt_meets_row_9(tmp_path: Path) -> None:
    _ledger(tmp_path, [("HaltSet", _halt()), ("HaltCleared", _halt_cleared())])
    row = _row9(tmp_path)
    assert row.met is True


def test_breaker_open_unmets_row_9(tmp_path: Path) -> None:
    breaker = {
        "source": "paper",
        "breaker": "exec_errors",
        "metric": "errors=5",
        "threshold": "errors<=3",
        "cooldown_s": 60,
    }
    _ledger(tmp_path, [("BreakerTripped", breaker)])
    row = _row9(tmp_path)
    assert row.met is False
    assert "breaker open: exec_errors" in row.reason


def test_kill_latch_unmets_row_9(tmp_path: Path) -> None:
    _ledger(tmp_path, [("HaltSet", _halt()), ("HaltCleared", _halt_cleared())])
    latch = tmp_path / "var" / "desk" / "KILLSWITCH"
    latch.parent.mkdir(parents=True, exist_ok=True)
    latch.write_text("operator stop\n", encoding="utf-8")
    row = _row9(tmp_path)
    assert row.met is False
    assert "kill latch present" in row.reason


def test_unreadable_ledger_unmets_row_9(tmp_path: Path) -> None:
    target = tmp_path / "var" / "ledger.sqlite"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"this is not sqlite")
    row = _row9(tmp_path)
    assert row.met is False
    assert row.reason == STOP_UNREADABLE


def test_no_ledger_keeps_pinned_unreadable_reason(tmp_path: Path) -> None:
    row = _row9(tmp_path)
    assert row.met is False
    # No ledger at all reports the stop_state reader's no-store reason (the
    # string main's wallet-cap safety test pins); STOP_UNREADABLE is kept
    # for a present-but-unreadable ledger file (test above).
    assert row.reason == "ledger unreadable: no ledger store configured"
