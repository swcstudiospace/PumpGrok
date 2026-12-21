"""Opt-in, tightening-only paper replay limits, separate from promotion parameters."""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from pumpgrok.core.risk_budget import RiskBudget


class PaperLimits(BaseModel):
    """Space entry opportunities by elapsed seconds, regardless of fill outcome."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    max_trades_per_day: int = Field(default=20, ge=1, le=RiskBudget().max_trades_per_day)
    min_signal_spacing_seconds: int = Field(default=0, ge=0, le=86400)

    def select(self, stamps: Sequence[float], *, next_at: float = 0) -> tuple[list[int], float]:
        """Keep earliest admissible signals. Return the cooldown for the next partition."""
        indices: list[int] = []
        previous = float("-inf")
        for index, stamp in enumerate(stamps):
            if stamp < previous:
                raise ValueError("unsorted entry signals")
            previous = stamp
            if stamp >= next_at:
                indices.append(index)
                next_at = stamp + self.min_signal_spacing_seconds
        return indices, next_at
