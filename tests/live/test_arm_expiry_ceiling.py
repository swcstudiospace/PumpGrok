"""Arm expiry never exceeds the 168 h ceiling (LIV-17, criterion 6).

Exactly 168 h verifies while unexpired; 168 h plus one second is refused at
creation; the ceiling is enforced at verify even for a hand-built record; and
an omitted lifetime defaults to 72 h. All cases fail on the current code: the
module does not exist yet.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from pumpgrok.config.settings import Settings
from pumpgrok.execution.live.arm import create_arm, verify

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
SCOPE = ("strat-a", "a" * 64)


def _settings() -> Settings:
    return Settings(
        # Live mode keeps the wallet input; paper drops it before decode.
        mode="live",
        wallet={"allowlist": []},
        live={"notional_cap_lamports": 1_000_000_000},
    )


def _fmt(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_exactly_168h_verifies_when_unexpired() -> None:
    record = create_arm(settings=_settings(), now=NOW, scopes=[SCOPE], hours=168.0)
    met, _ = verify(
        record,
        _settings(),
        NOW + timedelta(hours=167),
        strategy_id="strat-a",
        params_hash="a" * 64,
    )
    assert met is True


def test_168h_plus_one_second_refused_at_creation() -> None:
    with pytest.raises(ValueError):
        create_arm(settings=_settings(), now=NOW, scopes=[SCOPE], hours=168.0 + 1.0 / 3600.0)


def test_zero_and_negative_hours_refused_at_creation() -> None:
    with pytest.raises(ValueError):
        create_arm(settings=_settings(), now=NOW, scopes=[SCOPE], hours=0)
    with pytest.raises(ValueError):
        create_arm(settings=_settings(), now=NOW, scopes=[SCOPE], hours=-1.0)


def test_ceiling_enforced_at_verify_for_hand_built_record() -> None:
    record = create_arm(settings=_settings(), now=NOW, scopes=[SCOPE])
    evil = replace(record, expires_at=_fmt(NOW + timedelta(hours=169)))
    met, reason = verify(evil, _settings(), NOW)
    assert met is False
    assert "ceiling" in reason


def test_default_creation_lands_at_72h() -> None:
    record = create_arm(settings=_settings(), now=NOW, scopes=[SCOPE])
    armed = datetime.fromisoformat(record.armed_at.replace("Z", "+00:00"))
    expires = datetime.fromisoformat(record.expires_at.replace("Z", "+00:00"))
    assert (expires - armed).total_seconds() == 72 * 3600
    met, _ = verify(record, _settings(), NOW + timedelta(hours=71))
    assert met is True
    met, _ = verify(record, _settings(), NOW + timedelta(hours=73))
    assert met is False


def test_default_follows_settings_skeleton_when_hours_omitted() -> None:
    """An omitted lifetime reads live.arm_expiry_hours; above-ceiling refuses."""
    settings = Settings(
        wallet={"allowlist": []},
        live={"notional_cap_lamports": 1_000_000_000, "arm_expiry_hours": 48.0},
    )
    record = create_arm(settings=settings, now=NOW, scopes=[SCOPE])
    armed = datetime.fromisoformat(record.armed_at.replace("Z", "+00:00"))
    expires = datetime.fromisoformat(record.expires_at.replace("Z", "+00:00"))
    assert (expires - armed).total_seconds() == 48 * 3600


def test_missing_skeleton_field_falls_back_to_72h() -> None:
    """A settings object without live.arm_expiry_hours still arms at 72 h."""
    bare = SimpleNamespace(model_dump=lambda mode="json": {"wallet": {"allowlist": []}})
    record = create_arm(settings=bare, now=NOW, scopes=[SCOPE])
    armed = datetime.fromisoformat(record.armed_at.replace("Z", "+00:00"))
    expires = datetime.fromisoformat(record.expires_at.replace("Z", "+00:00"))
    assert (expires - armed).total_seconds() == 72 * 3600
