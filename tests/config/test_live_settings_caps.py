"""The 1 SOL notional ceiling still refuses a larger cap. LiveSettings is read, not edited."""

from __future__ import annotations

import os

import pytest

from pumpgrok.config.settings import ConfigError, LiveSettings, load_settings


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in list(os.environ):
        if name.upper().startswith("PUMPGROK_"):
            monkeypatch.delenv(name, raising=False)


def test_notional_cap_above_one_sol_refuses_on_load(clean_env: None) -> None:
    default = LiveSettings.model_fields["notional_cap_lamports"].default
    assert isinstance(default, int)
    above = default + 1
    with pytest.raises(ConfigError) as excinfo:
        load_settings(live={"notional_cap_lamports": above})
    text = "\n".join(excinfo.value.problems)
    assert "notional_cap_lamports" in text
    assert str(above) not in text


def test_arm_expiry_defaults_to_72h() -> None:
    assert LiveSettings().arm_expiry_hours == 72.0


def test_arm_expiry_loads_from_settings() -> None:
    assert load_settings(live={"arm_expiry_hours": 48.0}).live.arm_expiry_hours == 48.0


def test_arm_expiry_above_168h_refuses_on_load(clean_env: None) -> None:
    with pytest.raises(ConfigError) as excinfo:
        load_settings(live={"arm_expiry_hours": 169.0})
    assert "arm_expiry_hours" in "\n".join(excinfo.value.problems)


def test_arm_expiry_zero_refuses_on_load(clean_env: None) -> None:
    with pytest.raises(ConfigError):
        load_settings(live={"arm_expiry_hours": 0})
