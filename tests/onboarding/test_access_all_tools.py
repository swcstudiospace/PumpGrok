"""ONB-04 seat-level bulk access: one confirmation records every roster tool of one seat.

`onboarding access --seat <seat> --all-tools (--allow | --deny)` keeps the single-tool gate:
an interactive terminal, the operator account and the exact phrase `<allow|deny> <seat> all`.
Each refusal asserts that nothing was written. Every test runs in a temporary working directory,
never against the real desk ledger.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from pumpgrok.cli import EXIT_CONFIG, EXIT_OK, main
from pumpgrok.cli import onboarding as onboarding_cli
from pumpgrok.core.manifests import EXPECTED_SEAT_IDS, roster_tool_names
from pumpgrok.ledger import operator_choices as oc
from pumpgrok.ledger.store import LedgerStore

REPO_ROOT = Path(__file__).resolve().parents[2]
REPO_ROSTERS = REPO_ROOT / "contracts" / "tool-rosters"
SEAT = "bot-01-scout"
LEDGER = Path("var") / "ledger.sqlite"
CHOICES = Path("var") / "operator" / oc.CHOICES_NAME


@pytest.fixture
def operator_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    oc.init_key(Path("var") / "operator")
    return tmp_path


def _tools(seat: str = SEAT) -> list[str]:
    return sorted(roster_tool_names(REPO_ROSTERS, seat))


def _terminal(monkeypatch: pytest.MonkeyPatch, typed: str | None = None) -> None:
    monkeypatch.setattr(onboarding_cli, "_stdio_is_interactive", lambda: True)
    if typed is not None:
        monkeypatch.setattr("builtins.input", lambda _prompt="": typed)


def _no_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(onboarding_cli, "_stdio_is_interactive", lambda: False)


def _assert_nothing_written() -> None:
    assert not LEDGER.exists()
    assert not CHOICES.exists()


def _config_rows() -> list[dict]:
    store = LedgerStore(LEDGER)
    try:
        return store.read(types=["ConfigChanged"], limit=None)
    finally:
        store.close()


def _list(capsys: pytest.CaptureFixture[str]) -> dict:
    capsys.readouterr()
    assert main(["onboarding", "list"]) == EXIT_OK
    return json.loads(capsys.readouterr().out)


def _states(listing: dict, seat: str) -> dict[str, str]:
    return {row["tool"]: row["state"] for row in listing["seats"][seat]}


def _doctor_seat_status(capsys: pytest.CaptureFixture[str]) -> tuple[int, str]:
    capsys.readouterr()
    code = main(["doctor", "--json"])
    records = json.loads(capsys.readouterr().out)
    if isinstance(records, dict):
        records = records.get("inputs", records.get("records", []))
    status = next(r["status"] for r in records if r["name"] == "seat_tool_access")
    return code, status


@pytest.mark.parametrize(("decision", "state"), [("allow", "granted"), ("deny", "denied")])
def test_all_tools_records_every_roster_tool_of_the_seat(
    operator_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    decision: str,
    state: str,
) -> None:
    tools = _tools()
    assert len(tools) > 1
    _terminal(monkeypatch, typed=f"{decision} {SEAT} all")
    code = main(["onboarding", "access", "--seat", SEAT, "--all-tools", f"--{decision}"])
    captured = capsys.readouterr()
    assert code == EXIT_OK, captured.err
    payload = json.loads(captured.out)
    assert payload["seat"] == SEAT
    assert payload["tools"] == tools
    assert payload["decision"] == decision
    assert payload["count"] == len(tools)
    assert payload["by"]

    states = _states(_list(capsys), SEAT)
    assert set(states) == set(tools)
    assert set(states.values()) == {state}
    # Other seats are untouched.
    for other in EXPECTED_SEAT_IDS:
        if other != SEAT:
            assert set(_states(_list(capsys), other).values()) == {"not_granted"}
    # One bound ConfigChanged row per roster tool, exactly as single-tool grants write.
    decisions = oc.read_authority(Path("var") / "operator", LEDGER)
    for tool in tools:
        recorded = decisions[oc.tool_scope(SEAT, tool)]
        assert recorded.bound
        assert recorded.decision == decision
    key = (Path("var") / "operator" / oc.KEY_NAME).read_text(encoding="utf-8")
    assert key not in captured.out + captured.err


def test_all_tools_allow_for_every_seat_passes_doctor(
    operator_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert _doctor_seat_status(capsys)[1] == "missing"
    for seat in EXPECTED_SEAT_IDS:
        _terminal(monkeypatch, typed=f"allow {seat} all")
        assert main(["onboarding", "access", "--seat", seat, "--all-tools", "--allow"]) == EXIT_OK
        capsys.readouterr()
    listing = _list(capsys)
    for seat in EXPECTED_SEAT_IDS:
        assert set(_states(listing, seat).values()) == {"granted"}
    code, status = _doctor_seat_status(capsys)
    assert status == "present"
    assert code == EXIT_OK


def test_all_tools_deny_for_every_seat_is_recorded_as_denied(
    operator_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Deny is a recorded decision shown as `denied`; doctor still needs allows to pass."""
    for seat in EXPECTED_SEAT_IDS:
        _terminal(monkeypatch, typed=f"deny {seat} all")
        assert main(["onboarding", "access", "--seat", seat, "--all-tools", "--deny"]) == EXIT_OK
        capsys.readouterr()
    listing = _list(capsys)
    for seat in EXPECTED_SEAT_IDS:
        assert set(_states(listing, seat).values()) == {"denied"}
    assert _doctor_seat_status(capsys)[1] == "missing"


def test_single_tool_revoke_still_works_after_all_tools(
    operator_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    tool = _tools()[0]
    _terminal(monkeypatch, typed=f"allow {SEAT} all")
    assert main(["onboarding", "access", "--seat", SEAT, "--all-tools", "--allow"]) == EXIT_OK
    _terminal(monkeypatch, typed=f"revoke {SEAT} {tool}")
    assert main(["onboarding", "revoke", "--seat", SEAT, "--tool", tool]) == EXIT_OK
    states = _states(_list(capsys), SEAT)
    assert states[tool] != "granted"
    assert all(state == "granted" for name, state in states.items() if name != tool)


def test_all_tools_without_a_terminal_is_refused_and_writes_nothing(
    operator_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _no_terminal(monkeypatch)
    code = main(["onboarding", "access", "--seat", SEAT, "--all-tools", "--allow"])
    captured = capsys.readouterr()
    assert code == EXIT_CONFIG
    assert "interactive terminal" in captured.err
    _assert_nothing_written()


def test_all_tools_subprocess_without_terminal_writes_nothing(tmp_path: Path) -> None:
    """A real subprocess has no terminal on stdin, and a piped phrase does not help."""
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")}
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from pumpgrok.cli import main; sys.exit(main(sys.argv[1:]))",
            "onboarding",
            "access",
            "--seat",
            SEAT,
            "--all-tools",
            "--allow",
        ],
        cwd=tmp_path,
        env=env,
        input=f"allow {SEAT} all\n",
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == EXIT_CONFIG
    assert "unavailable" in result.stderr or "interactive terminal" in result.stderr
    assert not (tmp_path / "var" / "ledger.sqlite").exists()
    assert not (tmp_path / "var" / "operator" / oc.CHOICES_NAME).exists()


@pytest.mark.parametrize(
    "typed",
    ["yes", f"allow {SEAT}", f"allow {SEAT} all tools", "deny bot-01-scout all"],
)
def test_all_tools_wrong_phrase_is_refused_and_writes_nothing(
    operator_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    typed: str,
) -> None:
    _terminal(monkeypatch, typed=typed)
    code = main(["onboarding", "access", "--seat", SEAT, "--all-tools", "--allow"])
    assert code == EXIT_CONFIG
    assert "did not match" in capsys.readouterr().err
    _assert_nothing_written()


def test_all_tools_single_tool_phrase_does_not_confirm_the_seat(
    operator_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _terminal(monkeypatch, typed=f"allow {SEAT} {_tools()[0]}")
    assert main(["onboarding", "access", "--seat", SEAT, "--all-tools", "--allow"]) == EXIT_CONFIG
    assert "did not match" in capsys.readouterr().err
    _assert_nothing_written()


def test_all_tools_without_an_operator_key_is_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)
    _terminal(monkeypatch, typed=f"allow {SEAT} all")
    code = main(["onboarding", "access", "--seat", SEAT, "--all-tools", "--allow"])
    assert code == EXIT_CONFIG
    assert "unavailable" in capsys.readouterr().err
    _assert_nothing_written()


def test_all_tools_unknown_seat_is_a_usage_error(
    operator_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _terminal(monkeypatch, typed="allow bot-99-ghost all")
    code = main(["onboarding", "access", "--seat", "bot-99-ghost", "--all-tools", "--allow"])
    assert code == EXIT_CONFIG
    assert "unknown seat" in capsys.readouterr().err
    _assert_nothing_written()


@pytest.mark.parametrize(
    "argv",
    [
        ["onboarding", "access", "--seat", SEAT, "--tool", "ledger.read", "--all-tools", "--allow"],
        ["onboarding", "access", "--seat", SEAT, "--allow"],
        ["onboarding", "access", "--seat", SEAT, "--all-tools"],
        ["onboarding", "access", "--seat", SEAT, "--all-tools", "--allow", "--deny"],
        ["onboarding", "revoke", "--seat", SEAT, "--all-tools"],
    ],
)
def test_tool_and_all_tools_are_mutually_exclusive_and_required(
    operator_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
) -> None:
    _terminal(monkeypatch, typed=f"allow {SEAT} all")
    assert main(argv) == EXIT_CONFIG
    assert "usage error" in capsys.readouterr().err
    _assert_nothing_written()


def test_single_tool_access_output_is_unchanged(
    operator_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    tool = _tools()[0]
    _terminal(monkeypatch, typed=f"allow {SEAT} {tool}")
    assert main(["onboarding", "access", "--seat", SEAT, "--tool", tool, "--allow"]) == EXIT_OK
    payload = json.loads(capsys.readouterr().out)
    assert set(payload) == {"seat", "tool", "decision", "by"}
    assert payload["seat"] == SEAT
    assert payload["tool"] == tool
    assert payload["decision"] == "allow"
    states = _states(_list(capsys), SEAT)
    assert states[tool] == "granted"
    assert all(state == "not_granted" for name, state in states.items() if name != tool)
