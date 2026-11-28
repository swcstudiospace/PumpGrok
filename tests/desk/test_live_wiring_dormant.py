"""LIV-10 dormant half, criterion 13 dormant half: live-data wiring stays dormant.

While the gate is closed (paper mode, no env flag, no arm record -- the
production default) the live-data paper wiring must stay dormant:

- the closed gate yields the paper adapter from ``build_adapter`` even with
  a fully built live-data paper root beside it (the composed desk never
  consults the factory);
- ``build_live_paper`` refuses any non-paper mode (no mode string reaches
  past paper);
- zero place frames reach the signer client on the dormant path (shadow
  shape from 18-05: intended frames recorded, none sent);
- the reconcile path the dormant desk would invoke holds no timer, sleep
  or polling symbol (explicit invocation only);
- ``supervisor/live_paper.py`` imports neither the factory, the registry
  nor the signer client (dormant means unwired, not just uncalled).

Test-only: nothing here arms anything -- no env flag, no arm record, no
overlay change. The reconcile/shadow cases read the 18-05 modules and skip
until 18-05 merges (this branch cuts from main before that merge).
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

from pumpgrok.core.adapter import ExecutionMode
from pumpgrok.core.ids import IdFactory
from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.execution import PaperAdapter, build_adapter
from pumpgrok.execution.live.live_gate import LiveGate
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import FixtureClock
from pumpgrok.replay.rng import make_rng
from pumpgrok.risk.engine import RiskEngine
from pumpgrok.supervisor.live_paper import LivePaperError, build_live_paper

try:
    from pumpgrok.execution.live.reconcile import reconcile
except ImportError:  # 18-05 reconcile.py not merged yet
    reconcile = None  # type: ignore[assignment]

try:
    from pumpgrok.execution.live.shadow import (
        IntendedFrame,
        ShadowRecorder,
        ShadowSendRefused,
    )
except ImportError:  # 18-05 shadow.py not merged yet
    IntendedFrame = None  # type: ignore[assignment]
    ShadowRecorder = None  # type: ignore[assignment]
    ShadowSendRefused = None  # type: ignore[assignment]

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src" / "pumpgrok"
LIVE_PAPER_SRC = SRC / "supervisor" / "live_paper.py"
RECONCILE_SRC = SRC / "execution" / "live" / "reconcile.py"
SHADOW_SRC = SRC / "execution" / "live" / "shadow.py"

FACTORY_MODULE = "pumpgrok.execution.live_factory"

#: The live send surface the dormant path must never touch.
UNWIRED_MODULES = frozenset(
    {
        "pumpgrok.execution.live_factory",
        "pumpgrok.execution.live.registry",
        "pumpgrok.execution.live.signer_client",
    }
)

#: Timer/polling surface banned from the reconcile path (mirrors the 18-05
#: no-timer rule: resolution runs on explicit invocation only).
_BANNED_IMPORTS = frozenset({"time", "threading", "asyncio", "sched"})
_BANNED_NAMES = frozenset({"sleep", "Timer", "poll", "setitimer", "alarm"})

EPOCH_START = 1767225600.0  # 2026-01-01T00:00:00Z
NOW = "2026-10-20T00:00:00Z"


def _harness(tmp_path: Path):
    """One paper stack over a scratch ledger and engine."""
    clock = FixtureClock(start=EPOCH_START)
    ids = IdFactory(clock, make_rng())
    store = LedgerStore(tmp_path / "ledger.sqlite")
    risk = RiskEngine(store=store, budget=RiskBudget(), ids=ids, clock=clock)
    return clock, ids, store, risk


def _build_kwargs(tmp_path: Path):
    clock, ids, store, risk = _harness(tmp_path)
    return {
        "store": store,
        "risk": risk,
        "ids": ids,
        "clock": clock,
        "rng": make_rng(),
    }


def _closed_gate(tmp_path: Path) -> LiveGate:
    """A gate that stays closed: paper mode, no env flag, empty root."""
    return LiveGate(mode="paper", environ={}, root=tmp_path)


class _RecordingPlace:
    """A place stub that records every call; the dormant path never calls it."""

    def __init__(self) -> None:
        self.calls: list[object] = []

    async def __call__(self, request: object) -> None:
        self.calls.append(request)
        raise AssertionError("dormant path must not place")


def _build_live_data_root(tmp_path: Path, place: _RecordingPlace):
    store = LedgerStore(str(tmp_path / "live-data.sqlite"))
    return store, build_live_paper(
        mode=ExecutionMode.PAPER,
        store=store,
        clock=FixtureClock(0.0),
        place=place,
        params={"momentum_breakout": {"breakout_bps": 100}},
    )


def test_closed_gate_yields_paper_beside_live_data_root(tmp_path: Path) -> None:
    """LIV-10: a closed gate means paper even beside a live-data paper root."""
    place = _RecordingPlace()
    data_store, _root = _build_live_data_root(tmp_path, place)
    try:
        gate = _closed_gate(tmp_path)
        assert gate.check(now=NOW) != []
        adapter = build_adapter(object(), **_build_kwargs(tmp_path), live_gate=gate)
        assert isinstance(adapter, PaperAdapter)
        assert type(adapter).__name__ == "PaperAdapter"
        # The composed live-data desk placed nothing while dormant.
        assert place.calls == []
    finally:
        data_store.close()


def test_closed_gate_matches_no_gate_paper_shape(tmp_path: Path) -> None:
    """The closed gate delegates to paper exactly as the gateless default."""
    gate = _closed_gate(tmp_path)
    assert gate.check(now=NOW) != []
    gated = build_adapter(object(), **_build_kwargs(tmp_path), live_gate=gate)
    default = build_adapter(object(), **_build_kwargs(tmp_path))
    assert type(gated) is type(default)
    assert isinstance(gated, PaperAdapter)


@pytest.mark.parametrize(
    "mode",
    [
        ExecutionMode.LIVE,
        "live",
        "Live",
        "LIVE",
        "PAPER",
        "paper-event",
        "manual",
        "",
    ],
)
def test_live_paper_refuses_non_paper_modes(tmp_path: Path, mode: object) -> None:
    """No mode string reaches past paper: the root refuses before any wiring."""
    store = LedgerStore(str(tmp_path / "ledger.sqlite"))
    try:
        with pytest.raises(LivePaperError, match="paper mode"):
            build_live_paper(
                mode=mode,  # type: ignore[arg-type]
                store=store,
                clock=FixtureClock(0.0),
                place=_RecordingPlace(),
            )
    finally:
        store.close()


def test_dormant_path_imports_no_live_send_surface(tmp_path: Path) -> None:
    """Composing the dormant path pulls in no factory/registry/signer module."""
    before = set(sys.modules)
    place = _RecordingPlace()
    data_store, _root = _build_live_data_root(tmp_path, place)
    try:
        gate = _closed_gate(tmp_path)
        build_adapter(object(), **_build_kwargs(tmp_path), live_gate=gate)
    finally:
        data_store.close()
    leaked = {
        name
        for name in (set(sys.modules) - before)
        if any(name == wired or name.startswith(wired + ".") for wired in UNWIRED_MODULES)
    }
    assert leaked == set()
    assert place.calls == []


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    return imported


def test_live_paper_imports_no_factory_registry_or_signer() -> None:
    """Dormant means unwired: live_paper never names the live send surface."""
    imported = _imported_modules(LIVE_PAPER_SRC)
    offenders = {
        name
        for name in imported
        if any(name == wired or name.startswith(wired + ".") for wired in UNWIRED_MODULES)
    }
    assert offenders == set()


def _no_timer_symbols(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert not (imported & _BANNED_IMPORTS), imported & _BANNED_IMPORTS
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
    assert not (names & _BANNED_NAMES), names & _BANNED_NAMES


def test_reconcile_path_has_no_timers() -> None:
    """Resolution is explicit-invocation only: no timers in the reconcile path."""
    if not RECONCILE_SRC.exists():
        pytest.skip("18-05 reconcile.py not merged yet; timer guard lands with it")
    _no_timer_symbols(RECONCILE_SRC)
    if SHADOW_SRC.exists():
        _no_timer_symbols(SHADOW_SRC)
    if reconcile is None:
        pytest.skip("18-05 reconcile module not importable yet")

    assert reconcile([], {}) == ()


def test_shadow_records_intended_frames_without_sending() -> None:
    """Shadow shape: intended frames recorded, zero place frames sent."""
    if ShadowRecorder is None:
        pytest.skip("18-05 shadow.py not merged yet; send-surface proof lands with it")

    recorder = ShadowRecorder()
    gap = recorder.record(
        IntendedFrame(
            ticket_id="ticket-1",
            side="buy",
            mint="mint-1",
            amount_lamports=1_000,
            expected_fill_lamports=990,
            simulated_fill_lamports=975,
        )
    )
    assert gap.gap_lamports == -15
    assert recorder.sent_count == 0
    assert len(recorder.frames) == 1
    assert not hasattr(recorder, "transport")
    assert not hasattr(recorder, "send")
    with pytest.raises(ShadowSendRefused):
        recorder.attempted_send("ticket-1")
    assert recorder.sent_count == 0
    assert len(recorder.journal) == 1
