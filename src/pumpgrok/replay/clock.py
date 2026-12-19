"""Time sources (paper-engine.md 4.2, R27).

This is the only module in src/pumpgrok allowed to import `time`, `asyncio.sleep`,
`asyncio.timeout` or `asyncio.wait_for`. tests/safety/test_static_guards.py enforces
it. Everything else reads time through an injected Clock, so a replay reproduces
every timestamp, id and retry delay from the fixture alone.
"""

from __future__ import annotations

import asyncio
import heapq
import itertools
import time
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol


class Clock(Protocol):
    """The only time source. Every id, audit row, timeout and retry wait reads it."""

    def now(self) -> float: ...  # epoch seconds (UTC)

    def monotonic(self) -> float: ...

    def utc_iso(self) -> str: ...

    async def sleep(self, seconds: float) -> None: ...

    def timeout(self, seconds: float) -> AbstractAsyncContextManager[None]: ...


def format_ts_utc(epoch: float) -> str:
    """Render epoch seconds as the ledger `ts_utc` form, e.g. 2026-01-01T00:00:00.000001Z."""
    text = datetime.fromtimestamp(epoch, UTC).isoformat(timespec="microseconds")
    return text.replace("+00:00", "Z")


def parse_ts_utc(text: str) -> float:
    """Parse an ISO-8601 timestamp that carries an explicit UTC offset to epoch seconds."""
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError("timestamp has no UTC offset")
    return parsed.timestamp()


class WallClock:
    """Host time. The sole place the process reads its own clock."""

    def now(self) -> float:
        return time.time()

    def monotonic(self) -> float:
        return time.monotonic()

    def utc_iso(self) -> str:
        return format_ts_utc(self.now())

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)

    @asynccontextmanager
    async def timeout(self, seconds: float) -> AsyncIterator[None]:
        async with asyncio.timeout(seconds):
            yield


@dataclass(order=True)
class _Timer:
    when: float
    seq: int
    fire: Callable[[], None] = field(compare=False)
    active: bool = field(default=True, compare=False)
    owner: asyncio.Task[Any] | None = field(default=None, compare=False)
    held: bool = field(default=False, compare=False)


class FixtureClock:
    """Virtual time that never reads the host clock.

    Time moves only when the replay runner calls `advance_to(ts)` with the next fixture
    timestamp. Sleep and timeout deadlines sit in one heap and fire in `(when, seq)`
    order, so scheduling does not depend on asyncio internals or host CPU speed.
    """

    def __init__(self, start: float = 0.0) -> None:
        self._now = start
        self._timers: list[_Timer] = []
        self._seq = itertools.count()
        self._held_timeouts: dict[asyncio.Task[Any], list[tuple[_Timer, float]]] = {}
        self._timeout_hold_depth: dict[asyncio.Task[Any], int] = {}

    def now(self) -> float:
        return self._now

    def monotonic(self) -> float:
        return self._now

    def utc_iso(self) -> str:
        return format_ts_utc(self._now)

    def advance_to(self, ts: float) -> None:
        """Move virtual time forward to `ts`, firing every timer due on the way."""
        if ts < self._now:
            raise ValueError("virtual time cannot move backwards")
        while self._timers and self._timers[0].when <= ts:
            timer = heapq.heappop(self._timers)
            if not timer.active:
                continue
            self._now = timer.when
            timer.active = False
            timer.fire()
        self._now = ts

    def jump(self, delta_s: float) -> None:
        """Move virtual time by `delta_s` without reading any host clock.

        Replay/diagnostic only (INV-R-22 skew tests): a negative delta models
        an NTP step or a stale clock source. Forward jumps fire due timers
        exactly like `advance_to`; backward jumps only move `_now` (pending
        timers keep their `when` and fire on the next forward advance).
        """
        if delta_s >= 0:
            self.advance_to(self._now + delta_s)
            return
        self._now += delta_s

    def _schedule(self, delay: float, fire: Callable[[], None]) -> _Timer:
        if delay < 0:
            raise ValueError("delay must be non-negative")
        timer = _Timer(self._now + delay, next(self._seq), fire)
        heapq.heappush(self._timers, timer)
        return timer

    async def yield_to_loop(self) -> None:
        """Yield once so peer seat tasks run between fixture events.

        The single sanctioned suspension outside a timed wait: the runner is
        synchronous, so virtual time does not advance here; the next
        ``advance_to`` still fires every due timer in heap order.
        """
        await asyncio.sleep(0)

    async def sleep(self, seconds: float) -> None:
        """Suspend until virtual time reaches now + seconds (via `advance_to`)."""
        waiter: asyncio.Future[None] = asyncio.get_running_loop().create_future()

        def wake() -> None:
            if not waiter.done():
                waiter.set_result(None)

        self._schedule(seconds, wake)
        await waiter

    @asynccontextmanager
    async def timeout(self, seconds: float) -> AsyncIterator[None]:
        """Cancel the current task and raise TimeoutError when virtual time passes the deadline."""
        task = asyncio.current_task()
        if task is None:
            raise RuntimeError("timeout requires a running task")
        expired = False
        handled = False

        def expire() -> None:
            nonlocal expired
            expired = True
            task.cancel()

        timer = self._schedule(seconds, expire)
        timer.owner = task
        try:
            yield
        except asyncio.CancelledError:
            if expired:
                handled = True
                task.uncancel()
                raise TimeoutError from None
            raise
        finally:
            timer.active = False
            # If the timer is currently held by pause_timeouts, this clear
            # is what release checks: a context that exited while held is
            # never resurrected by the pause's exit.
            timer.held = False
            if expired and not handled:
                task.uncancel()

    @asynccontextmanager
    async def pause_timeouts(self) -> AsyncIterator[None]:
        """Freeze the calling task's timeout deadlines while the body runs.

        Virtual time still advances (and sleep timers still fire) exactly as
        usual; only the deadlines of timeouts the current task entered
        BEFORE the pause are held out of the timer heap, and each is
        re-armed on exit with the budget it had left on entry. Order
        settlement steps virtual time to elapse a seeded confirmation
        latency: that bookkeeping must not consume the seat cycle's timeout
        budget (owner ruling, 2026-12-11).

        The hold is scoped by task identity, precisely: timeouts owned by
        other tasks are untouched, and a timeout entered inside the body is
        not held either - it is charged as usual. That includes the
        timeouts the settlement child task runs under (the registry tool
        timeout and the paper adapter's confirm timeout): their deadlines
        are part of settlement semantics, not of the cycle budget, and they
        keep running on virtual time while the cycle's own deadline is
        held. Nested pauses in one task hold once and release once. If the
        body exits through a cancellation, the held timers are dropped
        instead of re-armed: their owning context is being torn down, and
        a re-armed timer could otherwise fire into a finished task. A
        cancellation the body caught and survived drops nothing — the
        pause exited normally, so the held timeouts resume intact.
        """
        task = asyncio.current_task()
        if task is None:
            raise RuntimeError("pause_timeouts requires a running task")
        depth = self._timeout_hold_depth.get(task, 0)
        self._timeout_hold_depth[task] = depth + 1
        if depth == 0:
            self._hold_timeouts(task)
        cancelled = False
        try:
            yield
        except asyncio.CancelledError:
            cancelled = True
            raise
        finally:
            depth = self._timeout_hold_depth.get(task, 1) - 1
            if depth > 0:
                self._timeout_hold_depth[task] = depth
            else:
                self._timeout_hold_depth.pop(task, None)
                if cancelled or task.done():
                    for timer, _remaining in self._held_timeouts.pop(task, []):
                        timer.held = False
                else:
                    self._release_timeouts(task)

    def _hold_timeouts(self, task: asyncio.Task[Any]) -> None:
        """Take the task's live timeout timers out of the heap, keeping each budget left."""
        held: list[tuple[_Timer, float]] = []
        kept: list[_Timer] = []
        for timer in self._timers:
            if timer.active and timer.owner is task:
                # A timer already due at entry (deadline exactly now) is
                # held with zero budget and fires on the first advance
                # after release, exactly as it would have unpaused.
                held.append((timer, max(0.0, timer.when - self._now)))
                timer.active = False
                timer.held = True
            else:
                kept.append(timer)
        if held:
            # Mutate in place: the heap list keeps its identity, so no
            # advance_to already holding a reference can be stranded.
            self._timers[:] = kept
            heapq.heapify(self._timers)
            # Extend rather than overwrite: a second hold for the same
            # task must never orphan timers an earlier hold recorded.
            self._held_timeouts.setdefault(task, []).extend(held)

    def _release_timeouts(self, task: asyncio.Task[Any]) -> None:
        """Re-arm the task's held timeout timers with the budget each had when held."""
        for timer, remaining in self._held_timeouts.pop(task, []):
            was_held = timer.held
            timer.held = False
            if task.done() or not was_held:
                # The timer's context exited while it was held (its own
                # finally cleared the flag): never resurrect it.
                continue
            timer.when = self._now + remaining
            timer.active = True
            heapq.heappush(self._timers, timer)
