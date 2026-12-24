"""A tools/call that outlives the request deadline reports an unknown outcome."""

from __future__ import annotations

import concurrent.futures

from conftest import HTTP_OK, rpc_call

from desk_gateway import server as gateway_server


def test_timed_out_call_is_unknown_not_failed(gateway, monkeypatch):  # type: ignore[no-untyped-def]
    base_url, tokens, _contracts, _reg, _manifests = gateway

    def _still_running(coro, _loop):  # type: ignore[no-untyped-def]
        coro.close()
        return concurrent.futures.Future()

    monkeypatch.setattr(gateway_server, "_CALL_TIMEOUT_S", 0.01)
    monkeypatch.setattr(gateway_server.asyncio, "run_coroutine_threadsafe", _still_running)
    status, body = rpc_call(
        base_url,
        "chief",
        "tools/call",
        tokens["chief"],
        {"name": "desk_brief", "arguments": {"task_id": "T-1"}},
    )
    assert status == HTTP_OK, body
    assert body["result"]["isError"] is True
    assert body["result"]["code"] == "unknown"
