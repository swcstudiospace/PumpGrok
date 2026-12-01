"""Strategy runtime with read-only contexts (STR-03).

:class:`StrategyRuntime` is the only entry point that drives strategies:
for each tape tick it calls ``on_tick`` on every registered strategy,
then ``decide`` once per strategy with a frozen context, and charges each
emitted :class:`~pumpgrok.strategies.base.Intent` against the strategy's
capital slice in the allocation. An over-slice Intent raises
:class:`AllocationError` (fail closed, never borrows across slices).
Hooks see the tape as of the current tick (prefix containment), so a
hook cannot observe a future tick through the context. Contexts are
frozen dataclasses, so mutation raises ``FrozenInstanceError``. The
runtime imports no Grok gateway, no engine agent, no network client,
and no timer; determinism comes from the tape, the allocation, and the
injected data only.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pumpgrok.strategies.allocation import Allocation
from pumpgrok.strategies.base import Intent, StrategyContext
from pumpgrok.strategies.tape import Tape, Tick

__all__ = ["StrategyRuntime"]


@dataclass(frozen=True)
class _RuntimeContext(StrategyContext):
    """Frozen context handed to hooks: tape snapshot, params, and now."""


class StrategyRuntime:
    """Drive strategies one tick at a time under slice accounting."""

    def __init__(
        self,
        tape: Tape,
        strategies: dict[str, Any],
        allocation: Allocation,
        params: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        if not strategies:
            raise ValueError("a runtime holds at least one strategy")
        self._tape = tape
        self._ticks: list[Tick] = list(tape.ticks)
        self._strategies = dict(strategies)
        self._allocation = allocation
        self._params = params or {}

    @property
    def tape(self) -> Tape:
        """The immutable tape being driven."""
        return self._tape

    def _drive(self, tick: Tick, index: int) -> list[Intent]:
        """Drive one tick at ``index``; charge slices; return its intents."""
        intents: list[Intent] = []
        prefix = tuple(self._ticks[: index + 1])
        for strategy_id, strategy in self._strategies.items():
            strategy.on_tick(tick)
            intent = strategy.decide(
                _RuntimeContext(
                    tape=prefix,
                    params=dict(self._params.get(strategy_id, {})),
                    now=tick.ts,
                )
            )
            if intent is None:
                continue
            if intent.strategy_id != strategy_id:
                raise ValueError(
                    f"strategy {strategy_id!r} emitted an intent for {intent.strategy_id!r}"
                )
            self._allocation.spend(intent.strategy_id, intent.size_lamports)
            intents.append(intent)
        return intents

    def run(self) -> list[Intent]:
        """Drive every tick; charge slices; return intents in emit order."""
        intents: list[Intent] = []
        for index, tick in enumerate(self._tape.ticks):
            intents.extend(self._drive(tick, index))
        return intents

    def step(self, tick: Tick) -> list[Intent]:
        """Append one tick and drive it; return the intents it emits.

        The per-tick drive is :meth:`run`'s, unchanged: every strategy sees
        ``on_tick`` then ``decide`` with the tape prefix ending at this tick,
        and emitted intents are charged against the allocation. Ticks must
        arrive in non-decreasing ``ts`` order (the tape invariant); an
        out-of-order tick raises ValueError and is not appended.

        A runtime is driven one way or the other: ``run()`` for a fixed
        construction tape, ``step()`` from an empty tape (the live
        composition). Ticks supplied at construction are context for
        ``step()``'s prefixes; ``step()`` never re-drives them.
        """
        if self._ticks and tick.ts < self._ticks[-1].ts:
            raise ValueError("runtime ticks must be in non-decreasing ts order")
        self._ticks.append(tick)
        return self._drive(tick, len(self._ticks) - 1)
