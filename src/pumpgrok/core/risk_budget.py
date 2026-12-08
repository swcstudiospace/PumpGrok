"""Per-seat ceilings and the desk-level risk budget (interfaces.md 2.9, R20).

The ONLY risk-budget schema. The config loader (``[risk]`` overlay keys) and the
bot manifests (``risk_budget``) both validate against this class, so one limit
cannot pass one check and fail the other.
"""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from pumpgrok.core.units import sol_to_lamports


class RiskBudget(BaseModel):
    """Per-seat ceilings and the desk-level budget. The ONLY risk-budget schema (R20).

    Fractions are of equity in 0..1 (never percent). Money is `int`; prices are
    `Decimal`. `paper_equity_sol` is the one SOL-denominated config value; it is
    converted to lamports once at load (R28).

    `paper_daily_loss_halt_fraction` is the temporary paper-only exemption
    from the INV-C-06 floor (owner-directed, 2026-12-08): unset by default,
    and when set it must lie in (0.05, 1.0]. It never widens
    `daily_loss_halt_fraction` itself; :meth:`daily_loss_halt_limit` reads
    it only for paper-mode engines.

    `paper_drawdown_halt_fraction` is the matching exemption for the
    drawdown halt (owner-directed, 2026-12-08): unset by default, and when
    set it must lie in (0.15, 1.0], so it can only widen the standard 0.15
    halt, never tighten it. `drawdown_halt_fraction` itself carries no
    invariant cap (INV-R-06 states the trip rule, not a config floor);
    :meth:`drawdown_halt_limit` reads the override only for paper-mode
    engines.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    max_trade_fraction: Decimal = Field(default=Decimal("0.02"), ge=0, le=1)
    max_token_fraction: Decimal = Field(default=Decimal("0.05"), ge=0, le=1)
    daily_loss_halt_fraction: Decimal = Field(default=Decimal("0.05"), ge=0, le=1)
    paper_daily_loss_halt_fraction: Decimal | None = Field(default=None)
    drawdown_halt_fraction: Decimal = Field(default=Decimal("0.15"), ge=0, le=1)
    paper_drawdown_halt_fraction: Decimal | None = Field(default=None)
    max_open_positions: int = Field(default=3, ge=0)
    max_trades_per_day: int = Field(default=20, ge=0)
    liquidity_floor_multiple: int = Field(default=10, ge=1)
    partial_fill_fraction: Decimal = Field(default=Decimal("0.02"), gt=0, le=1)
    paper_equity_sol: Decimal = Field(default=Decimal("10"), gt=0)

    @field_validator("daily_loss_halt_fraction")
    @classmethod
    def _cap_daily_loss(cls, v: Decimal) -> Decimal:
        if v > Decimal("0.05"):
            raise ValueError(f"daily_loss_halt_fraction {v} exceeds the 0.05 cap (INV-C-06)")
        return v

    @field_validator("paper_daily_loss_halt_fraction")
    @classmethod
    def _validate_paper_daily_loss_override(cls, v: Decimal | None) -> Decimal | None:
        # The paper exemption exists only to widen the paper halt, never to
        # tighten or disable it by accident: a value at or below the 0.05
        # floor belongs in daily_loss_halt_fraction itself, and anything
        # above 1.0 is meaningless. Out-of-range values are refused at load
        # (fail fast) rather than silently ignored.
        if v is not None and not Decimal("0.05") < v <= Decimal("1.0"):
            raise ValueError(
                f"paper_daily_loss_halt_fraction {v} is outside the paper exemption "
                "range (0.05, 1.0]; use daily_loss_halt_fraction to lower the halt"
            )
        return v

    @field_validator("paper_drawdown_halt_fraction")
    @classmethod
    def _validate_paper_drawdown_override(cls, v: Decimal | None) -> Decimal | None:
        # Same shape as the daily-loss exemption: the override exists only
        # to widen the paper halt, never to tighten it by accident. The
        # standard drawdown halt is 0.15 (INV-R-06); a value at or below it
        # belongs in drawdown_halt_fraction itself, and anything above 1.0
        # is meaningless. Out-of-range values are refused at load (fail
        # fast) rather than silently ignored.
        if v is not None and not Decimal("0.15") < v <= Decimal("1.0"):
            raise ValueError(
                f"paper_drawdown_halt_fraction {v} is outside the paper exemption "
                "range (0.15, 1.0]; use drawdown_halt_fraction to lower the halt"
            )
        return v

    def daily_loss_halt_limit(self, mode: str) -> Decimal:
        """Effective daily-loss halt fraction for an engine running in ``mode``.

        INV-C-06 caps ``daily_loss_halt_fraction`` at 0.05 in every mode, and
        that field is never widened. The owner-directed paper exemption
        (2026-12-08, temporary, for the paper window only) substitutes
        ``paper_daily_loss_halt_fraction`` when it is set AND ``mode`` is
        ``"paper"``. Any other mode reads the capped field, so a
        configuration carrying the override cannot produce a live budget
        above 0.05.
        """
        if mode == "paper" and self.paper_daily_loss_halt_fraction is not None:
            return self.paper_daily_loss_halt_fraction
        return self.daily_loss_halt_fraction

    def drawdown_halt_limit(self, mode: str) -> Decimal:
        """Effective drawdown halt fraction for an engine running in ``mode``.

        ``drawdown_halt_fraction`` carries no invariant cap (INV-R-06 states
        the trip rule, not a config floor), and this resolver never widens
        it for live: the owner-directed paper exemption (2026-12-08,
        temporary, for the paper window only) substitutes
        ``paper_drawdown_halt_fraction`` when it is set AND ``mode`` is
        ``"paper"``. Any other mode reads the configured field, so a
        configuration carrying the override cannot change a live engine's
        drawdown halt.
        """
        if mode == "paper" and self.paper_drawdown_halt_fraction is not None:
            return self.paper_drawdown_halt_fraction
        return self.drawdown_halt_fraction

    @property
    def paper_equity_lamports(self) -> int:
        return budget_equity_lamports(self)

    @property
    def may_open_exposure(self) -> bool:
        return self.max_trade_fraction > 0 and self.max_open_positions > 0


def budget_equity_lamports(budget: RiskBudget) -> int:
    """Configured paper equity in lamports, rounded half up (the one SOL-to-lamports rule).

    Every equity source (scheduler, engine, tools, the budget property) goes through here,
    so one configured value yields one lamport amount on every path.
    """
    return sol_to_lamports(budget.paper_equity_sol)
