"""HOST-06: failed final writes exit non-zero and are recorded."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from pumpgrok.ledger.store import LedgerStore, recreate_ledger_db
from pumpgrok.replay.clock import FixtureClock
from pumpgrok.replay.rng import make_rng
from pumpgrok.supervisor import lifecycle
from pumpgrok.supervisor.health_server import shutdown_exit_code
from pumpgrok.supervisor.lifecycle import shutdown
from pumpgrok.supervisor.scheduler import ROSTER, Supervisor


def attempt_final_write(path: str, payload: dict | None) -> tuple[int, dict]:
    """Simulate a final health write; returns (exit_code, final_output)."""
    try:
        if payload is None:
            raise OSError("simulated write failure")
        Path(path).write_text(str(payload), encoding="utf-8")
    except OSError as exc:
        return shutdown_exit_code(True), {"shutdown": "failed", "error": type(exc).__name__}
    return shutdown_exit_code(False), {"shutdown": "ok"}


def test_failed_write_exits_non_zero() -> None:
    assert shutdown_exit_code(True) == 1


def test_failed_write_recorded(tmp_path: Path) -> None:
    code, out = attempt_final_write(str(tmp_path / "health.json"), None)
    assert code == 1
    assert out["shutdown"] == "failed"
    assert "error" in out


def test_successful_write_exits_zero(tmp_path: Path) -> None:
    target = tmp_path / "health.json"
    code, out = attempt_final_write(str(target), {"ok": True})
    assert code == 0
    assert out["shutdown"] == "ok"
    assert target.exists()


def test_failure_recorded_in_output_shape() -> None:
    code, out = attempt_final_write("/nonexistent-dir/health.json", {"ok": True})
    assert code == 1
    assert "error" in out


async def _ok(ctx: object) -> dict[str, bool]:
    return {"ok": True}


def _store(tmp_path: Path) -> LedgerStore:
    path = tmp_path / "ledger.sqlite"
    recreate_ledger_db(path)
    store = LedgerStore(str(path))
    store.set_meta("initial_equity_lamports", "10000000000")
    return store


def _supervisor(store: LedgerStore, clock: FixtureClock) -> Supervisor:
    return Supervisor(
        store=store, clock=clock, rng=make_rng(13), cycles=dict.fromkeys(ROSTER, _ok)
    )


def _run(
    tmp_path: Path, health_path: Path, store: LedgerStore, supervisor: Supervisor
) -> int:
    return asyncio.run(
        shutdown(
            supervisor,
            store=store,
            health_path=str(health_path),
            journal_dir=str(tmp_path / "journal"),
            trades_path=str(tmp_path / "trades.jsonl"),
        )
    )


def test_shutdown_success_records_ok_and_exits_zero(tmp_path: Path) -> None:
    clock = FixtureClock(start=5_000.0)
    store = _store(tmp_path)
    try:
        supervisor = _supervisor(store, clock)
        health_path = tmp_path / "health.json"
        assert _run(tmp_path, health_path, store, supervisor) == 0
        body = json.loads(health_path.read_text(encoding="utf-8"))
        assert body["status"] == "stopped"
        assert body["shutdown"] == "ok"
    finally:
        store.close()


def test_shutdown_snapshot_failure_exits_nonzero_and_records(
    tmp_path: Path, monkeypatch: object
) -> None:
    clock = FixtureClock(start=5_000.0)
    store = _store(tmp_path)
    try:
        supervisor = _supervisor(store, clock)

        def _boom(*args: object, **kwargs: object) -> None:
            raise OSError("simulated snapshot failure")

        monkeypatch.setattr(store, "write_snapshot", _boom)  # type: ignore[arg-type]
        health_path = tmp_path / "health.json"
        assert _run(tmp_path, health_path, store, supervisor) != 0
        body = json.loads(health_path.read_text(encoding="utf-8"))
        assert body["status"] == "stopped"
        assert body["shutdown"] == "failed"
    finally:
        store.close()


def test_shutdown_export_failure_exits_nonzero_and_records(
    tmp_path: Path, monkeypatch: object
) -> None:
    clock = FixtureClock(start=5_000.0)
    store = _store(tmp_path)
    try:
        supervisor = _supervisor(store, clock)

        def _boom(*args: object, **kwargs: object) -> None:
            raise OSError("simulated export failure")

        monkeypatch.setattr(lifecycle, "export_ledger", _boom)
        health_path = tmp_path / "health.json"
        assert _run(tmp_path, health_path, store, supervisor) != 0
        body = json.loads(health_path.read_text(encoding="utf-8"))
        assert body["status"] == "stopped"
        assert body["shutdown"] == "failed"
    finally:
        store.close()


def test_shutdown_health_write_failure_exits_nonzero(tmp_path: Path) -> None:
    clock = FixtureClock(start=5_000.0)
    store = _store(tmp_path)
    try:
        supervisor = _supervisor(store, clock)
        blocker = tmp_path / "blocker"
        blocker.write_text("not a dir", encoding="utf-8")
        health_path = blocker / "health.json"
        assert _run(tmp_path, health_path, store, supervisor) != 0
    finally:
        store.close()
