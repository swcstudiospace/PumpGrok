"""Egress proxy plumbing for the one socket factory (SPE-41344).

Deployments whose only egress is an operator-configured proxy name it with
the standard proxy variables. The transport must hand that proxy to httpx
and websockets explicitly: httpx keeps trust_env=False (its NO_PROXY parsing
rejects [::1] entries outright), and websockets treats proxy=None as
"no proxy", so the previous hardcoded proxy=None could never connect from
such a deployment. Offline: client constructions are captured, no socket
is opened.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any, ClassVar

import pytest

from pumpgrok.datafeed import transport
from pumpgrok.datafeed.transport import HttpxJsonRpc, _env_proxy, open_websocket

_PROXY = "http://proxy.example:3128"
_ENV_NAMES = ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy")


@pytest.fixture(autouse=True)
def _clear_proxy_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in _ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


def test_env_proxy_absent_is_none() -> None:
    assert _env_proxy() is None


def test_env_proxy_reads_https_first(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALL_PROXY", "http://all.example:3128")
    monkeypatch.setenv("HTTPS_PROXY", _PROXY)
    assert _env_proxy() == _PROXY


def test_env_proxy_skips_empty_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HTTPS_PROXY", "")
    monkeypatch.setenv("https_proxy", _PROXY)
    assert _env_proxy() == _PROXY


class _FakeResponse:
    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, object]:
        return {"jsonrpc": "2.0", "result": "ok", "id": 1}


class _FakeAsyncClient:
    captured: ClassVar[dict[str, Any]] = {}

    def __init__(self, **kwargs: Any) -> None:
        _FakeAsyncClient.captured = kwargs

    async def __aenter__(self) -> _FakeAsyncClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None

    async def post(self, url: str, json: dict[str, object]) -> _FakeResponse:
        return _FakeResponse()


async def test_http_transport_passes_explicit_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HTTPS_PROXY", _PROXY)
    monkeypatch.setattr(transport.httpx, "AsyncClient", _FakeAsyncClient)
    result = await HttpxJsonRpc().send(
        "https://api.mainnet-beta.solana.com",
        {"jsonrpc": "2.0", "id": 1, "method": "getHealth", "params": []},
    )
    assert result == {"jsonrpc": "2.0", "result": "ok", "id": 1}
    assert _FakeAsyncClient.captured["proxy"] == _PROXY
    assert _FakeAsyncClient.captured["trust_env"] is False


async def test_http_transport_without_env_proxy_is_direct(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(transport.httpx, "AsyncClient", _FakeAsyncClient)
    await HttpxJsonRpc().send(
        "https://api.mainnet-beta.solana.com",
        {"jsonrpc": "2.0", "id": 1, "method": "getHealth", "params": []},
    )
    assert _FakeAsyncClient.captured["proxy"] is None


class _FakeSocket:
    def __aiter__(self) -> AsyncIterator[object]:
        return self._frames()

    async def _frames(self) -> AsyncIterator[object]:
        yield {"message": "subscribed"}


class _FakeConnection:
    captured: ClassVar[dict[str, Any]] = {}

    def __init__(self, url: str, **kwargs: Any) -> None:
        _FakeConnection.captured = {"url": url, **kwargs}

    async def __aenter__(self) -> _FakeSocket:
        return _FakeSocket()

    async def __aexit__(self, *exc: object) -> None:
        return None


async def test_open_websocket_passes_explicit_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HTTPS_PROXY", _PROXY)
    monkeypatch.setattr(transport, "connect", _FakeConnection)
    frames = [
        frame async for frame in open_websocket("wss://pumpportal.fun/api/data", stream="portal")
    ]
    assert frames == [{"message": "subscribed"}]
    assert _FakeConnection.captured["proxy"] == _PROXY


async def test_open_websocket_without_env_proxy_is_direct(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(transport, "connect", _FakeConnection)
    _ = [frame async for frame in open_websocket("wss://pumpportal.fun/api/data", stream="portal")]
    assert _FakeConnection.captured["proxy"] is None
