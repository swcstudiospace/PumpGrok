"""Recording wrappers and the one socket factory for the live-data paper path.

Only this module opens a network socket. Callers receive a transport from
``make_read_transport`` or an async iterator from ``open_websocket``. Frames are
redacted before they are recorded: header values are dropped, and query
parameters named api-key, key or token are replaced with REDACTED.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from collections.abc import AsyncIterator, Callable, Mapping
from typing import Any, NamedTuple, Protocol

import httpx
from websockets.asyncio.client import connect

from pumpgrok.datafeed.readonly import (
    ALLOWED_PORTAL_METHODS,
    ReadOnlyBoundary,
    ReadTransport,
    _validate_endpoint,
)
from pumpgrok.replay.clock import Clock, WallClock
from pumpgrok.replay.live_recorder import TRANSACTION_STREAM

log = logging.getLogger(__name__)

_QUERY_RE = re.compile(
    r"(?i)(?P<name>api[-_]?key|secret|token|(?<![A-Za-z_-])key)=(?P<value>[^&\s\"']*)"
)
# Header names and a nested headers object. Dropped whole so no header value is recorded.
_DROPPED_KEYS = frozenset(
    {
        "authorization",
        "proxy-authorization",
        "cookie",
        "set-cookie",
        "api-key",
        "x-api-key",
        "headers",
    }
)
_HTTP_TIMEOUT_S = 10.0
_WS_MAX_QUEUE = 16
_PROXY_ENV_NAMES = ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy")


def _env_proxy() -> str | None:
    """The deployment egress proxy from the environment, or None for a direct connection.

    Some deployments can only reach the internet through an operator-configured
    proxy named by the standard proxy variables. The value is passed to the
    client libraries explicitly: httpx keeps trust_env=False, so its NO_PROXY
    parsing (which rejects this deployment's [::1] entries) never runs, and
    websockets receives the proxy it would otherwise have disabled. The proxy
    is a relay only; ReadOnlyBoundary still validates the endpoint and gates
    every method before the transport is invoked.
    """
    for name in _PROXY_ENV_NAMES:
        value = os.environ.get(name)
        if value:
            return value
    return None


class _FrameRecorder(Protocol):
    def record_frame(self, raw: dict[str, object]) -> None: ...


def redact_text(text: str) -> str:
    """Replace API key, secret, token and key query values. The parameter name stays."""
    return _QUERY_RE.sub(lambda match: f"{match.group('name')}=REDACTED", text)


def redact(value: object) -> object:
    """Drop header values and redact secret query parameters in any nested string."""
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, dict):
        cleaned: dict[object, object] = {}
        for key, item in value.items():
            if isinstance(key, str) and key.lower() in _DROPPED_KEYS:
                continue
            cleaned[key] = redact(item)
        return cleaned
    return value


def _object_payload(raw: object) -> dict[str, object]:
    """Decode one inbound frame to a JSON object, then redact it."""
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    decoded: object = json.loads(raw) if isinstance(raw, str) else raw
    redacted = redact(decoded)
    if not isinstance(redacted, dict):
        raise ValueError("websocket frame is not a JSON object")
    return redacted


class HttpxJsonRpc:
    """JSON-RPC POST over httpx. Constructed only by ``make_read_transport``."""

    async def send(self, url: str, frame: dict[str, object]) -> object:
        async with httpx.AsyncClient(
            timeout=_HTTP_TIMEOUT_S, trust_env=False, proxy=_env_proxy()
        ) as client:
            response = await client.post(url, json=frame)
            response.raise_for_status()
            body = response.json()
        if not isinstance(body, dict):
            raise RuntimeError("JSON-RPC response is not an object")
        return body


def make_read_transport(endpoint: str) -> ReadTransport:
    """The only socket factory. Validates the endpoint, then builds the HTTP transport."""
    _validate_endpoint(endpoint)
    return HttpxJsonRpc()


async def open_websocket(url: str, *, stream: str) -> AsyncIterator[object]:
    """Open one read-only websocket and yield each decoded inbound message.

    ``stream`` names the feed (portal or logs) so a test double can route frames.
    The real opener does not use it beyond requiring the caller to name the feed.
    """
    del stream
    _validate_endpoint(url)
    async with connect(url, proxy=_env_proxy(), max_queue=_WS_MAX_QUEUE) as socket:
        async for message in socket:
            yield message


_ACK_TIMEOUT_S = 15.0
_END: object = object()


class WebsocketSession:
    """One persistent read-only websocket: subscription frames out, data frames in.

    The two subscription channels (PumpPortal, Solana logs) are websockets, not
    HTTP: a subscription is written to the socket and its acknowledgement read
    back from the same socket, interleaved with the data frames the subscription
    produces. A single reader task owns the socket. :meth:`send` registers the
    response it awaits (a predicate over decoded frames); the reader hands a
    matching frame to the waiter and queues every other frame for
    :meth:`frames`, so a data frame that arrives while a subscription is being
    acknowledged is buffered, never consumed as the acknowledgement.
    """

    def __init__(
        self,
        url: str,
        *,
        clock: Clock | None = None,
        connect_fn: Callable[..., Any] | None = None,
    ) -> None:
        _validate_endpoint(url)
        self._url = url
        self._clock = clock if clock is not None else WallClock()
        self._connect_fn = connect_fn
        self._context: Any = None
        self._socket: Any = None
        self._reader: asyncio.Task[None] | None = None
        self._data: asyncio.Queue[object] = asyncio.Queue()
        self._waiter: (
            tuple[Callable[[dict[str, object]], bool], asyncio.Future[dict[str, object]]] | None
        ) = None
        self._send_lock = asyncio.Lock()
        self._failure: BaseException | None = None

    async def _ensure(self) -> Any:
        if self._socket is not None:
            return self._socket
        factory = self._connect_fn if self._connect_fn is not None else connect
        self._context = factory(self._url, proxy=_env_proxy(), max_queue=_WS_MAX_QUEUE)
        self._socket = await self._context.__aenter__()
        self._reader = asyncio.create_task(self._read())
        return self._socket

    async def _read(self) -> None:
        try:
            async for message in self._socket:
                payload = _object_payload(message)
                waiter = self._waiter
                if waiter is not None and waiter[0](payload):
                    self._waiter = None
                    if not waiter[1].done():
                        waiter[1].set_result(payload)
                    continue
                await self._data.put(payload)
        except Exception as exc:
            # Not a swallow: the failure is stored and re-raised to the waiter
            # and to frames() consumers when the stream ends (see the finally).
            log.warning("websocket session read failed (%s)", type(exc).__name__)
            self._failure = exc
        finally:
            waiter = self._waiter
            self._waiter = None
            if waiter is not None and not waiter[1].done():
                failure = self._failure
                if failure is None:
                    failure = ConnectionError("websocket closed before its response arrived")
                waiter[1].set_exception(failure)
            await self._data.put(_END)

    async def send(
        self,
        frame: dict[str, object],
        *,
        is_response: Callable[[dict[str, object]], bool],
    ) -> dict[str, object]:
        """Write ``frame`` and return the first inbound frame ``is_response`` accepts."""
        async with self._send_lock:
            socket = await self._ensure()
            future: asyncio.Future[dict[str, object]] = asyncio.get_running_loop().create_future()
            self._waiter = (is_response, future)
            try:
                await socket.send(json.dumps(frame))
                async with self._clock.timeout(_ACK_TIMEOUT_S):
                    return await future
            finally:
                if self._waiter is not None and self._waiter[1] is future:
                    self._waiter = None

    async def frames(self) -> AsyncIterator[object]:
        """Yield data frames in arrival order; end (or raise) when the socket does."""
        await self._ensure()
        while True:
            item = await self._data.get()
            if item is _END:
                if self._failure is not None:
                    raise self._failure
                return
            yield item

    async def aclose(self) -> None:
        if self._reader is not None:
            self._reader.cancel()
            await asyncio.gather(self._reader, return_exceptions=True)
            self._reader = None
        if self._context is not None:
            await self._context.__aexit__(None, None, None)
            self._context = None
            self._socket = None


def _is_portal_ack(payload: dict[str, object]) -> bool:
    """PumpPortal subscription ack: a ``message`` frame that is not a data frame."""
    return "message" in payload and "txType" not in payload


def _is_rpc_response(request_id: object) -> Callable[[dict[str, object]], bool]:
    """JSON-RPC response matcher: same id, carrying a result or an error."""

    def matches(payload: dict[str, object]) -> bool:
        return payload.get("id") == request_id and ("result" in payload or "error" in payload)

    return matches


class RoutedReadTransport:
    """A :class:`ReadTransport` that routes each method to the channel carrying it.

    Portal subscriptions and ``logsSubscribe`` are websocket-only methods: they
    are sent over their persistent :class:`WebsocketSession` and the
    acknowledgement is read back from that socket. Every other allowlisted call
    is a plain JSON-RPC POST over the injected HTTP transport. The read-only
    boundary still gates every method before this transport is invoked; routing
    changes the channel, never the destination set.
    """

    def __init__(
        self,
        *,
        http: ReadTransport,
        portal: WebsocketSession,
        logs: WebsocketSession,
    ) -> None:
        self._http = http
        self._portal = portal
        self._logs = logs

    async def send(self, url: str, frame: dict[str, object]) -> object:
        method = frame.get("method")
        if method in ALLOWED_PORTAL_METHODS:
            return await self._portal.send(frame, is_response=_is_portal_ack)
        if method == "logsSubscribe":
            return await self._logs.send(frame, is_response=_is_rpc_response(frame.get("id")))
        return await self._http.send(url, frame)

    def portal_frames(self) -> AsyncIterator[object]:
        """The portal session's data frames (creations and migrations)."""
        return self._portal.frames()

    def logs_frames(self) -> AsyncIterator[object]:
        """The logs session's data frames (logsNotification payloads)."""
        return self._logs.frames()

    async def aclose(self) -> None:
        await self._portal.aclose()
        await self._logs.aclose()


class Arrival(NamedTuple):
    """One decoded inbound frame, or the end of one socket, stamped with its arrival time.

    ``payload`` is None only on a socket's final arrival. ``failure`` is set when the
    socket ended by raising instead of closing.
    """

    stream: str
    ts: float
    payload: dict[str, object] | None = None
    failure: BaseException | None = None


async def read_arrivals(
    frames: AsyncIterator[object],
    *,
    stream: str,
    now: Callable[[], float],
    inbox: asyncio.Queue[Arrival],
    wake: asyncio.Event,
) -> None:
    """Drain one socket into ``inbox`` as ``Arrival`` records, then mark its end.

    Runs as its own task. Every queued arrival sets ``wake`` so the consumer can wait on
    both sockets at once. The consumer waits only on ``wake`` and ``inbox``, so a consumer
    timeout never cancels the socket generator and a quiet socket is not finalised. A decode
    failure or socket error is queued as the last arrival and re-raised by the consumer.
    Cancellation is not caught; it ends the task at shutdown.
    """
    try:
        async for message in frames:
            ts = now()
            await inbox.put(Arrival(stream, ts, _object_payload(message)))
            wake.set()
    except Exception as exc:
        await inbox.put(Arrival(stream, now(), failure=exc))
        wake.set()
        return
    await inbox.put(Arrival(stream, now()))
    wake.set()


class RecordingJsonRpc:
    """Read transport that records getTransaction responses before returning them.

    ``rpc`` and ``portal`` go through ``ReadOnlyBoundary``, which refuses any
    method outside its allowlist before the inner transport is called. A
    getTransaction response is recorded as a transaction frame
    ``{signature, response}`` so a rebuild can answer that read from the feed.
    Other allowlisted methods are not feed frames: a rebuild refuses unknown
    streams, and a subscribe response does not produce an observation.
    """

    def __init__(
        self,
        endpoint: str,
        transport: ReadTransport,
        recorder: _FrameRecorder | None,
        clock: Clock,
    ) -> None:
        del clock
        self._inner = transport
        self._recorder = recorder
        self._boundary = ReadOnlyBoundary(endpoint=endpoint, transport=self)

    async def send(self, url: str, frame: dict[str, object]) -> object:
        response = await self._inner.send(url, frame)
        self._record_transaction(frame, response)
        return response

    async def rpc(self, method: str, params: list[object]) -> object:
        return await self._boundary.rpc(method, params)

    async def portal(self, method: str) -> object:
        return await self._boundary.portal(method)

    def _record_transaction(self, frame: Mapping[str, object], response: object) -> None:
        if self._recorder is None or frame.get("method") != "getTransaction":
            return
        params = frame.get("params")
        signature = params[0] if isinstance(params, list) and params else None
        if not isinstance(signature, str) or not isinstance(response, dict):
            return
        self._recorder.record_frame(
            {
                "stream": TRANSACTION_STREAM,
                "payload": {"signature": signature, "response": response},
            }
        )
