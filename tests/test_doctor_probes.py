"""Doctor probes of the served /healthz and /metrics endpoints (Phase 5, plan 05-07).

Probes use stdlib ``urllib`` (no curl in slim images). A probe is ``ok`` only
for HTTP 200; anything else (refused, 503 degraded, wrong port) is ``warn``.
Warnings never fail the report: ``pumpgrok doctor`` still exits 0.
"""

from __future__ import annotations

import asyncio
import json
import socket
import urllib.request
from pathlib import Path

from pumpgrok.config.settings import Settings
from pumpgrok.doctor import (
    ABSENT,
    FORBIDDEN,
    HMAC_ENV,
    NOT_READ,
    OPTIONAL,
    PRESENT,
    REQUIREMENTS,
    doctor_report,
    failing_inputs,
    input_inventory,
    inventory_json,
    probe_served_endpoints,
)
from pumpgrok.replay.clock import FixtureClock
from pumpgrok.supervisor.health import HealthServer
from pumpgrok.supervisor.scheduler import build_serve_replay

SMOKE = Path(__file__).resolve().parent / "fixtures" / "replay" / "smoke"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_probe_reports_unreachable_endpoints_as_warn() -> None:
    probes = probe_served_endpoints(_free_port())
    assert [probe.name for probe in probes] == ["/healthz", "/metrics"]
    assert all(probe.ok is False for probe in probes)
    assert all("warn" in probe.line() for probe in probes)


def test_probe_reports_served_endpoints_as_ok(tmp_path) -> None:
    _run_served_probe_test(tmp_path)


def _read_healthz(port: int) -> dict:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=5) as resp:
        return json.loads(resp.read())


def _run_served_probe_test(tmp_path) -> None:
    clock = FixtureClock(start=1_700_000_000.0)
    supervisor, metrics, store = build_serve_replay(
        SMOKE,
        Settings(mode="paper").filter,
        seed=20260101,
        clock=clock,
        ledger_path=tmp_path / "ledger.sqlite",
    )
    try:
        asyncio.run(supervisor.tick_once())
        server = HealthServer(
            clock,
            supervisor.health_status,
            supervisor.ready,
            get_metrics=metrics.exposition,
        )

        async def _run() -> tuple[list, int]:
            port = await server.start("127.0.0.1", 0)
            try:
                probes = await asyncio.to_thread(probe_served_endpoints, port)
                body = await asyncio.to_thread(_read_healthz, port)
                return probes, body
            finally:
                await server.stop()

        probes, body = asyncio.run(_run())
        assert all(probe.ok is True for probe in probes)
        assert all("ok " in probe.line() for probe in probes)
        assert body["ledger_source"] == "replay"
    finally:
        store.close()


def test_doctor_report_includes_endpoint_probes_when_unbound(
    capsys,
) -> None:
    lines = doctor_report(Settings(mode="paper"))
    assert any("/healthz" in line for line in lines)
    assert any("/metrics" in line for line in lines)
    assert lines[-1].startswith("doctor:")


def test_doctor_report_default_carries_v4_markers_and_probes() -> None:
    lines = doctor_report(Settings(mode="paper"))
    text = "\n".join(lines)
    for marker in ("bus", "source", "grok-budget", "stages", "kills", "signer"):
        assert marker in text, f"missing v4 section {marker}"
    assert any("/healthz" in line for line in lines)
    assert any("/metrics" in line for line in lines)
    assert lines[-1].startswith("doctor:")


def test_doctor_report_unbound_port_warn_shape() -> None:
    assert Settings(mode="paper").health.port == 0
    lines = doctor_report(Settings(mode="paper"))
    warns = [line for line in lines if line.startswith("warn")]
    assert "warn  /healthz (not served: health.port=0, only `run --serve` binds a port)" in warns
    assert "warn  /metrics (not served: health.port=0, only `run --serve` binds a port)" in warns


HMAC_SECRET = "desk-hmac-sentinel-18-08"  # pragma: allowlist secret (test sentinel)


def _record_by_name(records, name: str):
    return next(record for record in records if record.name == name)


def test_live_requirement_forbids_hmac_key() -> None:
    """LIV-11: live mode names hmac_confirmation_key FORBIDDEN; paper keeps it OPTIONAL."""
    assert input_inventory(Settings(mode="live"), "live", environ={}) is not None
    assert REQUIREMENTS["live"]["hmac_confirmation_key"] == FORBIDDEN
    assert REQUIREMENTS["paper"]["hmac_confirmation_key"] == OPTIONAL


def test_desk_environ_hmac_key_fails_live_inputs() -> None:
    """LIV-11: a desk environ carrying the HMAC key is flagged by failing_inputs in live mode."""
    records = input_inventory(Settings(mode="live"), "live", environ={HMAC_ENV: HMAC_SECRET})
    hmac = _record_by_name(records, "hmac_confirmation_key")
    assert hmac.required_for_mode == FORBIDDEN
    assert hmac.status == PRESENT
    assert hmac.source == "env"
    assert hmac in failing_inputs(records)


def test_absent_live_hmac_key_is_not_a_failure() -> None:
    """LIV-11: a forbidden-but-absent HMAC key passes; absence is the desk default."""
    records = input_inventory(Settings(mode="live"), "live", environ={})
    hmac = _record_by_name(records, "hmac_confirmation_key")
    assert hmac.required_for_mode == FORBIDDEN
    assert hmac.status == ABSENT
    assert hmac.source == "none"
    assert hmac not in failing_inputs(records)


def test_paper_hmac_optional_and_wallet_unread() -> None:
    """LIV-11: paper never reads the wallet input and the HMAC key stays optional."""
    environ = {HMAC_ENV: HMAC_SECRET}  # pragma: allowlist secret (test sentinel)
    environ["PUMPGROK_WALLET__ALLOWLIST"] = '["7x9a"]'
    records = input_inventory(Settings(mode="paper"), "paper", environ=environ)
    hmac = _record_by_name(records, "hmac_confirmation_key")
    assert hmac.required_for_mode == OPTIONAL
    assert hmac not in failing_inputs(records)
    wallet = _record_by_name(records, "wallet_public_address")
    assert wallet.required_for_mode == NOT_READ
    assert wallet.status == NOT_READ


def test_inventory_names_sources_without_values() -> None:
    """LIV-11: the inventory names the HMAC source but never carries its value."""
    records = input_inventory(Settings(mode="live"), "live", environ={HMAC_ENV: HMAC_SECRET})
    assert HMAC_SECRET not in inventory_json(records)
    assert HMAC_SECRET not in repr(records)
