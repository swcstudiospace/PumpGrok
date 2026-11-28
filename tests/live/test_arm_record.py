"""The arm record verifies against the configuration hash and expiry (LIV-04).

A matching hash with a future expiry verifies; any settings change, a passed
expiry, a lifetime past the 168 h ceiling, or a naive bound fails closed. All
cases fail on the current code: the module and its fields do not exist yet.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from pumpgrok.config.settings import Settings
from pumpgrok.execution.live.arm import (
    ArmRecord,
    ScopeBinding,
    create_arm,
    settings_hash,
    verify,
)

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
SCOPE = ("strat-a", "a" * 64)
VALID_KEY = "FVen3X669xLzsi6N2V91DoiyzHzg1uAgqiT8jZ9nS96Z"


def _settings(**overrides) -> Settings:
    """Real settings; overrides replace whole section inputs."""
    inputs: dict = {
        # Live mode keeps the wallet input; paper drops it before decode.
        "mode": "live",
        "wallet": {"allowlist": []},
        "live": {"notional_cap_lamports": 1_000_000_000},
    }
    inputs.update(overrides)
    return Settings(**inputs)


def _arm(**kwargs) -> ArmRecord:
    args = {"settings": _settings(), "now": NOW, "scopes": [SCOPE]}
    args.update(kwargs)
    return create_arm(**args)


def _fmt(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_matching_hash_and_unexpired_verifies() -> None:
    record = _arm()
    met, _ = verify(record, _settings(), NOW)
    assert met is True


@pytest.mark.parametrize(
    "changed",
    [
        {"live": {"notional_cap_lamports": 500_000_000}},
        {"live": {"arm_expiry_hours": 48.0}},
        {"live": {"enabled": True}},
        {"wallet": {"allowlist": [VALID_KEY]}},
    ],
)
def test_changed_settings_fail_verification(changed: dict) -> None:
    """Any settings change moves the hash, so the arm no longer verifies."""
    record = _arm()
    met, reason = verify(record, _settings(**changed), NOW)
    assert met is False
    assert "hash mismatch" in reason


def test_expired_record_fails() -> None:
    record = _arm()
    met, reason = verify(record, _settings(), NOW + timedelta(hours=73))
    assert met is False
    assert "expired" in reason


def test_expiry_beyond_ceiling_refused_at_creation() -> None:
    with pytest.raises(ValueError):
        _arm(hours=169.0)


def test_expiry_beyond_ceiling_fails_verify_for_hand_built_record() -> None:
    """A hand-built record past the ceiling fails at verify, even unexpired."""
    record = _arm()
    evil = replace(record, expires_at=_fmt(NOW + timedelta(hours=169)))
    met, reason = verify(evil, _settings(), NOW)
    assert met is False
    assert "ceiling" in reason


def test_naive_bounds_fail_verification() -> None:
    record = _arm()
    naive_expiry = replace(record, expires_at="2026-12-01T00:00:00")
    met, reason = verify(naive_expiry, _settings(), NOW)
    assert met is False
    assert "expires_at" in reason
    naive_armed = replace(record, armed_at="2026-11-28T12:00:00")
    met, reason = verify(naive_armed, _settings(), NOW)
    assert met is False
    assert "armed_at" in reason

def test_settings_hash_is_deterministic_and_settings_sensitive() -> None:
    """The arm hash is stable for identical settings and moves with any change."""
    assert settings_hash(_settings()) == settings_hash(_settings())
    assert settings_hash(_settings()) != settings_hash(
        _settings(live={"notional_cap_lamports": 1})
    )


def test_scope_binding_carries_exact_pair() -> None:
    binding = ScopeBinding(*SCOPE)
    assert (binding.strategy_id, binding.params_hash) == SCOPE
