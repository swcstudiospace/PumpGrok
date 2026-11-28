"""The armed-live record: config-hash binding, expiry and strategy scope (LIV-04, LIV-17).

An arm binds one operator action to the exact configuration it was reviewed
against (sha256 over the canonical settings JSON, the same shape as the live
confirmation record in cli/verbs_ops.py), a UTC expiry, and a non-empty list
of (strategy id, parameter-set hash) scopes. Any settings change, a rotated
parameter hash, or a passed expiry fails verification, and a new arm is needed.

Hash equality plus Clock-based expiry only: no HMAC, no key material, no
network calls, no ledger writes, no timers. Time arrives only via the ``now``
argument, which must be timezone-aware; the gate keeps passing its injected
Clock and the arm never reads wall time. D18-1 holds: nothing here sends,
signs, or connects.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from pumpgrok.config.sections.core import (
    DEFAULT_ARM_EXPIRY_HOURS,
    MAX_ARM_EXPIRY_HOURS,
)
from pumpgrok.core.idempotency import canonical_json

__all__ = [
    "DEFAULT_ARM_EXPIRY_HOURS",
    "MAX_ARM_EXPIRY_HOURS",
    "ArmRecord",
    "ScopeBinding",
    "create_arm",
    "settings_hash",
    "verify",
]

#: Hard ceiling on one arm lifetime, in seconds (168 h, LIV-17).
MAX_ARM_LIFETIME_SECONDS = int(MAX_ARM_EXPIRY_HOURS * 3600)


@dataclass(frozen=True)
class ScopeBinding:
    """One armed (strategy id, parameter-set hash) pair, matched by exact equality."""

    strategy_id: str
    params_hash: str


@dataclass(frozen=True)
class ArmRecord:
    """A verified arm: config hash, UTC ISO-8601 bounds, and non-empty scopes."""

    config_hash: str
    armed_at: str
    expires_at: str
    scopes: tuple[ScopeBinding, ...]


def _jsonable(value: Any) -> Any:
    """Coerce a settings dump to canonical_json input: floats become repr strings."""
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def settings_hash(settings: Any) -> str:
    """sha256 over the canonical JSON of the settings dump.

    Same shape as the live confirmation record: ``model_dump(mode="json")``
    coerced so floats become repr strings, then ``canonical_json``.
    Raises ValueError when the settings object cannot be hashed.
    """
    try:
        dump = settings.model_dump(mode="json")
    except AttributeError as exc:
        raise ValueError("arm needs a settings object with model_dump") from exc
    try:
        text = canonical_json(_jsonable(dump))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"arm cannot hash settings: {exc}") from exc
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _format_utc(moment: datetime) -> str:
    """Format an aware datetime as UTC ISO-8601 with a Z suffix."""
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_utc(value: Any) -> datetime | None:
    """Parse an ISO-8601 timestamp to aware UTC, or None when absent or naive."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is None:
        return None
    return moment.astimezone(UTC)


def _coerce_scope(entry: Any) -> ScopeBinding:
    """Normalize one scope entry to a ScopeBinding; refuse blanks loudly."""
    if isinstance(entry, ScopeBinding):
        strategy_id, params_hash = entry.strategy_id, entry.params_hash
    elif isinstance(entry, (tuple, list)) and len(entry) == 2:
        strategy_id, params_hash = entry
    else:
        raise ValueError("arm scope entries must be (strategy_id, params_hash) pairs")
    if not isinstance(strategy_id, str) or not strategy_id:
        raise ValueError("arm scope strategy_id must be a non-empty string")
    if not isinstance(params_hash, str) or not params_hash:
        raise ValueError("arm scope params_hash must be a non-empty string")
    return ScopeBinding(strategy_id=strategy_id, params_hash=params_hash)


def _default_hours(settings: Any) -> float:
    """Arm default lifetime from the settings skeleton, else the 72 h default."""
    live = getattr(settings, "live", None)
    hours = getattr(live, "arm_expiry_hours", None)
    if hours is None:
        return DEFAULT_ARM_EXPIRY_HOURS
    return float(hours)


def create_arm(
    *,
    settings: Any,
    now: datetime,
    scopes: Sequence[Any],
    hours: float | None = None,
) -> ArmRecord:
    """Arm the given scopes against the current settings at ``now``.

    ``hours`` defaults to the settings skeleton lifetime (72 h) and is refused
    above the 168 h ceiling. ``scopes`` must be non-empty. Raises ValueError
    on any refusal; creation never writes, sends, or signs.
    """
    if not isinstance(now, datetime) or now.tzinfo is None:
        raise ValueError("arm now must be a timezone-aware datetime")
    lifetime = _default_hours(settings) if hours is None else hours
    if not isinstance(lifetime, (int, float)) or not 0 < lifetime <= MAX_ARM_EXPIRY_HOURS:
        raise ValueError("arm hours must be in (0, 168]")
    normalized = tuple(_coerce_scope(entry) for entry in scopes)
    if not normalized:
        raise ValueError("arm scopes must list at least one (strategy_id, params_hash) pair")
    armed = now.astimezone(UTC)
    expires = armed + timedelta(hours=lifetime)
    return ArmRecord(
        config_hash=settings_hash(settings),
        armed_at=_format_utc(armed),
        expires_at=_format_utc(expires),
        scopes=normalized,
    )


class _Unmet(Exception):
    """Internal fail-closed signal: verify maps it to ``(False, reason)``."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _expected_hash(settings: Any) -> str:
    """Hash the current settings, or raise _Unmet when they cannot hash."""
    try:
        return settings_hash(settings)
    except ValueError as exc:
        raise _Unmet(f"arm cannot hash the current settings: {exc}") from exc


def _checked_config_hash(record: ArmRecord, expected: str) -> None:
    """Refuse a config hash that moved since arming, raising _Unmet."""
    if not isinstance(record.config_hash, str) or record.config_hash != expected:
        raise _Unmet("config hash mismatch: settings changed since arming; a new arm is needed")


def _checked_bounds(record: ArmRecord) -> tuple[datetime, datetime]:
    """Parse and order the arm bounds, raising _Unmet on any refusal."""
    armed = _parse_utc(record.armed_at)
    if armed is None:
        raise _Unmet("armed_at is not ISO-8601 UTC; want a timezone-aware timestamp")
    expires = _parse_utc(record.expires_at)
    if expires is None:
        raise _Unmet("expires_at is not ISO-8601 UTC; want a timezone-aware timestamp")
    if expires <= armed:
        raise _Unmet("expires_at is not after armed_at")
    if (expires - armed).total_seconds() > MAX_ARM_LIFETIME_SECONDS:
        raise _Unmet("arm lifetime exceeds the 168 h ceiling; a new arm is needed")
    return (armed, expires)


def _checked_freshness(expires: datetime, now: Any, expires_at: str) -> None:
    """Refuse a naive now or a passed expiry, raising _Unmet either way."""
    if not isinstance(now, datetime) or now.tzinfo is None:
        raise _Unmet("arm now is not a timezone-aware datetime")
    if now.astimezone(UTC) >= expires:
        raise _Unmet(f"arm expired at {expires_at}; a new arm is needed")


def _scope_reason(
    record: ArmRecord, strategy_id: str | None, params_hash: str | None
) -> str | None:
    """Scope verdict: raise _Unmet on refusal, the scoped reason, or None when unscoped."""
    if (strategy_id is None) != (params_hash is None):
        raise _Unmet("a scope candidate needs both strategy_id and params_hash")
    if strategy_id is None or params_hash is None:
        return None
    armed_pair = any(
        isinstance(entry, ScopeBinding)
        and entry.strategy_id == strategy_id
        and entry.params_hash == params_hash
        for entry in record.scopes
    )
    if not armed_pair:
        raise _Unmet("scope is not armed; a new arm is needed")
    return "arm verifies: settings, expiry and scope all hold"


def verify(
    record: Any,
    settings: Any,
    now: Any,
    *,
    strategy_id: str | None = None,
    params_hash: str | None = None,
) -> tuple[bool, str]:
    """Verify an arm against the current settings at ``now``.

    Returns (met, reason) and never raises on a bad record: unhashable
    settings, a hash mismatch, a missing or naive bound, a passed expiry, a
    lifetime past the 168 h ceiling, or an unlisted scope all report unmet
    with a reason naming the failure. A scope candidate needs both
    ``strategy_id`` and ``params_hash``; without a candidate only the hash and
    expiry are checked.
    """
    try:
        if not isinstance(record, ArmRecord):
            return (False, "not an arm record")
        _checked_config_hash(record, _expected_hash(settings))
        _, expires = _checked_bounds(record)
        _checked_freshness(expires, now, record.expires_at)
        scoped = _scope_reason(record, strategy_id, params_hash)
        if scoped is not None:
            return (True, scoped)
        return (True, "arm verifies against the current settings and has not expired")
    except _Unmet as exc:
        return (False, exc.reason)
