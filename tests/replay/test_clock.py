"""Clock and seeded-RNG contracts (paper-engine.md 4.2, R27)."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

import pytest

from pumpgrok.core.ids import IdFactory
from pumpgrok.replay import (
    DEFAULT_SEED,
    FixtureClock,
    WallClock,
    load_dataset,
    make_rng,
)
from pumpgrok.replay.fixtures import event_epoch

SMOKE = Path(__file__).resolve().parents[1] / "fixtures" / "replay" / "smoke"


async def test_fixture_clock_replays_fixture_timestamps_in_order() -> None:
    dataset = load_dataset(SMOKE)
    clock = FixtureClock()
    seen = []
    for event in dataset.events:
        clock.advance_to(event_epoch(event))
        seen.append(clock.now())
    assert seen == [event_epoch(event) for event in dataset.events]
    assert seen == sorted(seen)


def test_fixture_clock_refuses_to_move_backwards() -> None:
    clock = FixtureClock(start=100.0)
    clock.advance_to(100.0)
    with pytest.raises(ValueError, match="backwards"):
        clock.advance_to(99.0)


async def test_wall_clock_advances_monotonically() -> None:
    clock = WallClock()
    first = clock.monotonic()
    await clock.sleep(0.01)
    second = clock.monotonic()
    assert second >= first + 0.005
    assert clock.now() <= time.time() + 1.0


async def test_fixture_sleep_wakes_only_when_virtual_time_reaches_deadline() -> None:
    clock = FixtureClock(start=10.0)
    task = asyncio.create_task(clock.sleep(5.0))
    await asyncio.sleep(0)
    clock.advance_to(14.0)
    await asyncio.sleep(0)
    assert not task.done()
    clock.advance_to(15.0)
    await task
    assert clock.now() == 15.0


async def test_fixture_timeout_cancels_body_at_virtual_deadline() -> None:
    clock = FixtureClock(start=100.0)

    async def body() -> None:
        async with clock.timeout(5.0):
            await clock.sleep(10.0)

    task = asyncio.create_task(body())
    await asyncio.sleep(0)
    clock.advance_to(104.0)
    await asyncio.sleep(0)
    assert not task.done()
    clock.advance_to(105.0)
    with pytest.raises(TimeoutError):
        await task


async def test_pause_timeouts_keeps_settlement_advances_out_of_the_budget() -> None:
    clock = FixtureClock(start=0.0)

    async def body() -> str:
        async with clock.timeout(30.0):
            async with clock.pause_timeouts():
                clock.advance_to(120.0)
            await clock.sleep(29.0)
        return "done"

    task = asyncio.create_task(body())
    await asyncio.sleep(0)
    # The paused advance to 120 spent none of the 30 s budget; the deadline
    # re-armed at 150, so the sleep ending at 149 completes inside it.
    clock.advance_to(149.0)
    assert await task == "done"
    assert clock.now() == 149.0


async def test_pause_timeouts_still_charges_unpaused_advances() -> None:
    clock = FixtureClock(start=0.0)

    async def body() -> None:
        async with clock.timeout(30.0):
            async with clock.pause_timeouts():
                clock.advance_to(10.0)
            await clock.sleep(31.0)

    task = asyncio.create_task(body())
    await asyncio.sleep(0)
    clock.advance_to(20.0)
    await asyncio.sleep(0)
    assert not task.done()
    # 30 unpaused seconds are spent at t=40 (the sleep would end at t=41).
    clock.advance_to(40.0)
    with pytest.raises(TimeoutError):
        await task


async def test_pause_timeouts_leaves_peer_task_timeouts_alone() -> None:
    clock = FixtureClock(start=0.0)
    peer_outcome: list[str] = []

    async def peer() -> None:
        try:
            async with clock.timeout(10.0):
                await clock.sleep(60.0)
            peer_outcome.append("slept")
        except TimeoutError:
            peer_outcome.append("timed-out")

    async def settler() -> str:
        async with clock.timeout(30.0), clock.pause_timeouts():
            clock.advance_to(120.0)
        return "settled"

    peer_task = asyncio.create_task(peer())
    await asyncio.sleep(0)
    assert await asyncio.create_task(settler()) == "settled"
    await peer_task
    assert peer_outcome == ["timed-out"]


async def test_pause_timeouts_does_not_delay_sleeps() -> None:
    clock = FixtureClock(start=0.0)

    async def body() -> None:
        async with clock.timeout(30.0), clock.pause_timeouts():
            clock.advance_to(80.0)

    early = asyncio.create_task(clock.sleep(50.0))
    late = asyncio.create_task(clock.sleep(90.0))
    await asyncio.sleep(0)
    await asyncio.create_task(body())
    await asyncio.sleep(0)
    assert early.done()
    assert not late.done()
    clock.advance_to(90.0)
    await late


async def test_pause_timeouts_nests_without_releasing_early() -> None:
    clock = FixtureClock(start=0.0)

    async def body() -> str:
        async with clock.timeout(30.0):
            async with clock.pause_timeouts():
                clock.advance_to(50.0)
                async with clock.pause_timeouts():
                    clock.advance_to(100.0)
                # The inner exit must not re-arm: this advance is still paused,
                # so it cannot cross the deadline the way 100 + 30 would.
                clock.advance_to(150.0)
            await clock.sleep(1.0)
        return "done"

    task = asyncio.create_task(body())
    await asyncio.sleep(0)
    clock.advance_to(151.0)
    assert await task == "done"


async def test_pause_timeouts_drops_held_timers_on_a_cancelled_exit() -> None:
    clock = FixtureClock(start=0.0)
    async with clock.timeout(30.0):
        pause = clock.pause_timeouts()
        await pause.__aenter__()
        clock.advance_to(10.0)
        await pause.__aexit__(asyncio.CancelledError, asyncio.CancelledError(), None)
        # Dropped, not re-armed: the cycle timer is not live in the heap
        # while its context is still open, so it can never fire into the
        # torn-down task after the context exits either.
        assert not any(timer.active for timer in clock._timers)
    clock.advance_to(1_000.0)


async def test_pause_timeouts_survived_inner_cancellation_keeps_the_held_timeout() -> None:
    clock = FixtureClock(start=0.0)

    async def cycle() -> None:
        async with clock.timeout(30.0):
            async with clock.pause_timeouts():
                task = asyncio.current_task()
                assert task is not None
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.sleep(0)
                clock.advance_to(120.0)
            # The pause exited normally (the cancellation was caught and
            # survived inside the body), so the held timeout is re-armed
            # with its full remaining budget, not dropped.
            clock.advance_to(149.0)
            clock.advance_to(150.0)
            await asyncio.sleep(0)

    with pytest.raises(TimeoutError):
        await cycle()


async def test_pause_timeouts_never_resurrects_a_context_that_exited_while_held() -> None:
    clock = FixtureClock(start=0.0)
    timeout_cm = clock.timeout(30.0)
    await timeout_cm.__aenter__()
    pause = clock.pause_timeouts()
    await pause.__aenter__()
    # Inverted nesting: the timeout context exits while its timer is held.
    # Its finally retires the timer, so the pause's exit must not re-arm it.
    await timeout_cm.__aexit__(None, None, None)
    await pause.__aexit__(None, None, None)
    assert not any(timer.active for timer in clock._timers)
    clock.advance_to(1_000.0)


async def test_timeout_entered_inside_the_pause_is_still_charged() -> None:
    clock = FixtureClock(start=0.0)

    async def body() -> None:
        async with clock.pause_timeouts(), clock.timeout(10.0):
            await clock.sleep(60.0)

    task = asyncio.create_task(body())
    await asyncio.sleep(0)
    clock.advance_to(10.0)
    with pytest.raises(TimeoutError):
        await task


async def test_two_tasks_pause_concurrently_and_hold_only_their_own() -> None:
    clock = FixtureClock(start=0.0)
    done: list[str] = []

    async def worker(name: str, settle_s: float) -> None:
        async with clock.timeout(30.0):
            async with clock.pause_timeouts():
                clock.advance_to(clock.now() + settle_s)
                await clock.yield_to_loop()
            done.append(name)

    first = asyncio.create_task(worker("a", 100.0))
    await asyncio.sleep(0)
    second = asyncio.create_task(worker("b", 100.0))
    await asyncio.sleep(0)
    await first
    await second
    assert done == ["a", "b"]
    assert clock.now() == 200.0


async def test_timeout_due_exactly_at_pause_entry_still_fires_after_release() -> None:
    clock = FixtureClock(start=0.0)

    async def body() -> None:
        async with clock.timeout(0.0):
            async with clock.pause_timeouts():
                clock.advance_to(50.0)
            await clock.yield_to_loop()

    task = asyncio.create_task(body())
    await asyncio.sleep(0)
    # The deadline was exactly now at entry, so it was held with zero
    # budget and re-armed at 50: the first advance to it fires it.
    clock.advance_to(50.0)
    with pytest.raises(TimeoutError):
        await task


async def test_fixture_timeout_does_not_fire_after_body_completes() -> None:
    clock = FixtureClock(start=0.0)

    async def body() -> str:
        async with clock.timeout(5.0):
            await clock.sleep(1.0)
        return "done"

    task = asyncio.create_task(body())
    await asyncio.sleep(0)
    clock.advance_to(1.0)
    assert await task == "done"
    clock.advance_to(50.0)  # the stale deadline must not cancel anything now


def test_default_seed_is_the_documented_constant() -> None:
    assert DEFAULT_SEED == 20260101
    assert [make_rng().random() for _ in range(5)] == [
        make_rng(20260101).random() for _ in range(5)
    ]


def test_same_seed_replays_identical_sequence() -> None:
    first = make_rng(42)
    second = make_rng(42)
    assert [first.getrandbits(64) for _ in range(8)] == [second.getrandbits(64) for _ in range(8)]


def test_different_seeds_differ() -> None:
    assert make_rng(1).getrandbits(64) != make_rng(2).getrandbits(64)


def test_replayed_ids_are_byte_identical_for_same_fixture_and_seed() -> None:
    dataset = load_dataset(SMOKE)

    def run() -> list[str]:
        clock = FixtureClock()
        ids = IdFactory(clock, make_rng())
        out = []
        for event in dataset.events:
            clock.advance_to(event_epoch(event))
            out.append(ids.ulid())
        return out

    first = run()
    assert first == run()
    assert first == sorted(first)
