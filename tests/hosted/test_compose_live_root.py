"""HOST-16: compose desk stays on the bundled fixture; live root gated.

D19-5: the live-data paper root lands only with Phase 15 plus the OD-04 probe
review. Until then the default desk service runs the bundled fixture replay
command, no service carries --live-paper, and the OD-04 gate is not approved.
"""

from __future__ import annotations

from pathlib import Path

import yaml

FIXTURE = "tests/fixtures/replay/smoke"

_services = yaml.safe_load(Path("docker-compose.yml").read_text(encoding="utf-8"))["services"]


def _command(name: str) -> str:
    return " ".join(str(x) for x in _services[name].get("command", []))


def test_default_desk_runs_bundled_fixture() -> None:
    command = _command("pumpgrok")
    assert "--replay" in command
    assert FIXTURE in command


def test_no_live_paper_anywhere() -> None:
    text = Path("docker-compose.yml").read_text(encoding="utf-8")
    assert "--live-paper" not in text


def test_live_paper_gated_on_od04_review() -> None:
    env = _services["pumpgrok"].get("environment", {})
    assert env.get("PUMPGROK_OD04_PROBE_REVIEW") != "approved"


def test_fixture_only_under_replay_profile() -> None:
    replay = _services.get("pumpgrok-replay")
    assert replay is not None
    assert "replay" in replay["profiles"]
    command = " ".join(str(x) for x in replay["command"])
    assert "--replay" in command
    assert FIXTURE in command


def test_gateway_has_no_fixture_command() -> None:
    assert "command" not in _services["desk-gateway"]
