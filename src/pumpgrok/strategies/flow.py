"""Paper entry signals from observed per-mint trades, buyers and curve progress.

Use (t - window, t] for flow and as-of observations for cumulative counters.
Require a complete history with no gap larger than half a window. Each
strategy can emit at most one buy per mint, as with the price baselines.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import deque
from decimal import Decimal
from typing import Any

from pumpgrok.strategies.base import Intent, StrategyContext, bounds_for, strategy_version_id
from pumpgrok.strategies.tape import Tick

FLOW_DEFAULTS: dict[str, dict[str, int]] = {
    "trade_flow_imbalance": {"window_seconds": 30, "imbalance_bps": 3000},
    "buyer_acceleration": {"window_seconds": 30, "extra_buyers": 2},
    "bonding_curve_momentum": {"window_seconds": 30, "progress_bps": 50},
    "combined_flow": {
        "window_seconds": 30,
        "imbalance_bps": 3000,
        "extra_buyers": 2,
        "progress_bps": 50,
        "min_buy_lamports": 1000000000,
        "min_move_bps": 350,
    },
}


class _WindowStrategy(ABC):
    id: str
    windows = 1

    def __init__(self, params: dict[str, Any]) -> None:
        bounds = self.BOUNDS
        if params.keys() != bounds.keys():
            raise ValueError(f"{self.id} requires exactly {sorted(bounds)}")
        for key, (low, high) in bounds.items():
            value = params[key]
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"{self.id} {key} must be an integer within [{low}, {high}]")
        self._params = dict(params)
        self._window = int(params["window_seconds"])
        self._history: dict[str, deque[Tick]] = {}
        self._fired: set[str] = set()

    @property
    def BOUNDS(self) -> dict[str, tuple[int, int]]:
        return bounds_for(self.id)

    def version_id(self, params: dict[str, Any]) -> str:
        return strategy_version_id(self.id, params)

    def on_tick(self, tick: Tick) -> None:
        if tick.mint in self._fired:
            return
        history = self._history.setdefault(tick.mint, deque())
        if not self._observed(tick):
            history.clear()
            return
        if history and (
            not 0 <= tick.ts - history[-1].ts <= self._window / 2 or self._reset(history[-1], tick)
        ):
            history.clear()
        history.append(tick)
        cutoff = tick.ts - self._window * self.windows
        # Retain only the last observation at or before the left boundary.
        while len(history) > 1 and history[1].ts <= cutoff:
            history.popleft()

    def decide(self, context: StrategyContext) -> Intent | None:
        if not context.tape:
            return None
        tick = context.tape[-1]
        history = self._history.get(tick.mint)
        if not history or history[-1] != tick:
            return None
        if history[0].ts > tick.ts - self._window * self.windows:
            return None
        reason = self._signal(history)
        if reason is None:
            return None
        self._fired.add(tick.mint)
        del self._history[tick.mint]
        return Intent(self.id, "buy", tick.mint, 1_000_000, reason)

    @abstractmethod
    def _observed(self, tick: Tick) -> bool: ...

    def _reset(self, previous: Tick, current: Tick) -> bool:
        return False

    @abstractmethod
    def _signal(self, history: deque[Tick]) -> str | None: ...


class TradeFlowImbalanceStrategy(_WindowStrategy):
    """Net executed buy volume as a fraction of gross volume."""

    id = "trade_flow_imbalance"

    def _observed(self, tick: Tick) -> bool:
        return tick.buy_lamports is not None and tick.sell_lamports is not None

    def _signal(self, history: deque[Tick]) -> str | None:
        buy = sell = 0
        cutoff = history[-1].ts - self._window
        for tick in history:
            if tick.ts > cutoff:
                buy += tick.buy_lamports or 0
                sell += tick.sell_lamports or 0
        if not buy:
            return None
        bps = (buy - sell) * 10_000 // (buy + sell)
        return f"buy imbalance {bps}bps" if bps >= self._params["imbalance_bps"] else None


class BuyerAccelerationStrategy(_WindowStrategy):
    """Change in the number of new unique buyers across two equal windows."""

    id = "buyer_acceleration"
    windows = 2

    def _observed(self, tick: Tick) -> bool:
        return tick.buyers is not None

    def _reset(self, previous: Tick, current: Tick) -> bool:
        return (current.buyers or 0) < (previous.buyers or 0)

    def _signal(self, history: deque[Tick]) -> str | None:
        midpoint = history[-1].ts - self._window
        middle = next(t for t in reversed(history) if t.ts <= midpoint)
        first, mid, last = history[0].buyers, middle.buyers, history[-1].buyers
        if first is None or mid is None or last is None:
            return None
        extra = (last - mid) - (mid - first)
        return f"new buyers increased by {extra}" if extra >= self._params["extra_buyers"] else None


class BondingCurveMomentumStrategy(_WindowStrategy):
    """Absolute gain in completion, measured in basis points of a full curve."""

    id = "bonding_curve_momentum"

    def _observed(self, tick: Tick) -> bool:
        return tick.curve_progress is not None and tick.curve_progress < 1

    def _signal(self, history: deque[Tick]) -> str | None:
        start = Decimal(str(history[0].curve_progress))
        end = Decimal(str(history[-1].curve_progress))
        bps = int((end - start) * 10_000)
        return f"curve advanced {bps}bps" if bps >= self._params["progress_bps"] else None


class CombinedFlowStrategy(_WindowStrategy):
    """Require all three signals together, plus recent volume and price movement.

    Price movement is a backward-looking cost hurdle, never a forecast. The
    desk checks actual liquidity, risk and slippage again at execution.
    """

    id = "combined_flow"
    windows = 2

    def _observed(self, tick: Tick) -> bool:
        return (
            tick.buyers is not None
            and tick.buy_lamports is not None
            and tick.sell_lamports is not None
            and tick.curve_progress is not None
            and tick.curve_progress < 1
            and tick.price_lamports > 0
        )

    def _reset(self, previous: Tick, current: Tick) -> bool:
        return (current.buyers or 0) < (previous.buyers or 0)

    def _signal(self, history: deque[Tick]) -> str | None:
        last = history[-1]
        midpoint = last.ts - self._window
        middle = next(t for t in reversed(history) if t.ts <= midpoint)
        extra = (last.buyers or 0) - 2 * (middle.buyers or 0) + (history[0].buyers or 0)
        if extra < self._params["extra_buyers"]:
            return None
        buys = sells = 0
        for point in history:
            if point.ts > midpoint:
                buys += point.buy_lamports or 0
                sells += point.sell_lamports or 0
        if buys < self._params["min_buy_lamports"]:
            return None
        imbalance = (buys - sells) * 10_000 // (buys + sells)
        progress = int(
            (Decimal(str(last.curve_progress)) - Decimal(str(middle.curve_progress))) * 10_000
        )
        move = (last.price_lamports - middle.price_lamports) * 10_000 // middle.price_lamports
        if (
            imbalance < self._params["imbalance_bps"]
            or progress < self._params["progress_bps"]
            or move < self._params["min_move_bps"]
        ):
            return None
        return f"flow {imbalance}bps, extra buyers {extra}, curve {progress}bps, move {move}bps"
