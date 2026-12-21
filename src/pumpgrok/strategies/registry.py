"""Static strategy registry (STR-01, D-01).

Only registered strategies can be instantiated through this surface.
Adding a strategy requires a reviewed change to the static registry.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from typing import Any, cast

from pumpgrok.strategies.base import STRATEGY_IDS, STRATEGY_MODULES, bounds_for

__all__ = ["STRATEGY_IDS", "get_strategy_bounds", "is_known_strategy", "registered_ids"]


def registered_ids() -> tuple[str, ...]:
    """All registered ids in declaration order."""
    return STRATEGY_IDS


def is_known_strategy(strategy_id: str) -> bool:
    """Whether an id is registered."""
    return strategy_id in STRATEGY_IDS


def get_strategy_bounds(strategy_id: str) -> dict[str, tuple[int, int]]:
    """Declared BOUNDS for a registered id; refuses unknown ids."""
    if strategy_id not in STRATEGY_IDS:
        raise ValueError(f"unknown strategy id: {strategy_id!r}")
    return bounds_for(strategy_id)


def resolve_factory(strategy_id: str) -> Callable[..., Any]:
    """Import and return the concrete strategy class for an id (never silent)."""

    if strategy_id not in STRATEGY_IDS:
        raise ValueError(f"unknown strategy id: {strategy_id!r}")
    module_name = (
        "pumpgrok.strategies.legacy"
        if strategy_id == "legacy_screening"
        else STRATEGY_MODULES[strategy_id]
    )
    module = importlib.import_module(module_name)
    cls_name = {
        "legacy_screening": "LegacyScreeningStrategy",
        "momentum_breakout": "MomentumBreakoutStrategy",
        "new_launch_sniper": "NewLaunchSniperStrategy",
        "mean_reversion": "MeanReversionStrategy",
        "trade_flow_imbalance": "TradeFlowImbalanceStrategy",
        "buyer_acceleration": "BuyerAccelerationStrategy",
        "combined_flow": "CombinedFlowStrategy",
        "bonding_curve_momentum": "BondingCurveMomentumStrategy",
    }[strategy_id]
    factory = getattr(module, cls_name, None)
    if factory is None:
        factory = module
    return cast(Callable[..., Any], factory)
