"""The 19 R34 step checks plus halt detection mixed into RiskEngine."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from pumpgrok.core.adapter import OrderRequest
    from pumpgrok.core.approvals import ApprovalRecord
    from pumpgrok.core.ids import Clock
    from pumpgrok.core.risk_budget import RiskBudget
    from pumpgrok.engine.reputation import ReputationBook
    from pumpgrok.ledger.store import LedgerStore
    from pumpgrok.risk.limits import EngineLimits

from pumpgrok.core.errors import CorruptState
from pumpgrok.core.ids import calling_seat
from pumpgrok.ledger.reducer import LedgerState
from pumpgrok.ledger.store import LedgerInconsistent
from pumpgrok.ledger.views import equity_lamports
from pumpgrok.replay.clock import parse_ts_utc
from pumpgrok.risk.engine.constants import (
    BUY_SEAT,
    FLOOR_HALTED_DAILY,
    RULE_EXIT_REASONS,
    SELL_SEAT,
    SYSTEM_EXIT_REASONS,
)
from pumpgrok.risk.engine.model import _Fail, _StepCtx, _suppress_integrity, halt_key
from pumpgrok.risk.strategy_slice import (
    SliceConfig,
    spent_from_ledger,
    strategy_cap,
    strategy_held_basis,
)

#: Resolver the desk wires to authorise a live exit mint (LIV-15, criterion 17).
#: It sees the folded ledger state, the order, the exit reason and the strategy
#: id, and returns which of the four mint conditions hold. The engine ANDs the
#: result with its own open-position check and fails closed on any resolver
#: error, so a missing or broken resolver refuses every live exit.
LiveExitResolver = Callable[
    ["LedgerState", "OrderRequest", str | None, str | None], "LiveExitAuthorization"
]


@dataclass(frozen=True)
class LiveExitAuthorization:
    """The four LIV-15 conditions for one live exit mint. All default to False.

    ``position_open`` mirrors the engine's own holding check; ``arm_valid`` is
    the 18-03 arm record (bound strategy id plus parameter-set hash, unexpired);
    ``verified`` is the verification condition; ``strategy_listed`` is
    membership in the strategy registry. ``authorized`` is the conjunction:
    any missing condition refuses without minting.
    """

    position_open: bool = False
    arm_valid: bool = False
    verified: bool = False
    strategy_listed: bool = False

    @property
    def authorized(self) -> bool:
        """True only when every mint condition holds."""
        return self.position_open and self.arm_valid and self.verified and self.strategy_listed

    def missing(self) -> str:
        """Comma-separated names of the missing conditions, for the refusal detail."""
        return ",".join(
            name
            for name, held in (
                ("position_open", self.position_open),
                ("arm_valid", self.arm_valid),
                ("verified", self.verified),
                ("strategy_listed", self.strategy_listed),
            )
            if not held
        )


# Verdict of ``evaluate_halts`` when a halt is already latched; never a breach reason.
HALT_ALREADY_ACTIVE = "already_active"


class _EngineSteps:
    """The 19 R34 step checks plus halt detection."""

    if TYPE_CHECKING:
        _store: LedgerStore
        _budget: RiskBudget
        _limits: EngineLimits
        _clock: Clock
        _mode: Literal["paper", "live"]
        _autonomy: Literal["manual-ticket", "autonomous-paper"]
        _reputation: ReputationBook | None
        _live_check: Callable[[], list[str]] | None
        _live_exit_resolver: LiveExitResolver | None
        _observe_only: frozenset[str]
        _slice_config: SliceConfig | None
        _get_reserves: Callable[[str], tuple[int, int] | None] | None

        def _fold(self) -> LedgerState: ...
        def _now_ts(self) -> str: ...
        def _mint_autonomous(
            self, order: OrderRequest, exit_reason: str | None
        ) -> ApprovalRecord: ...
        def _mint_autonomous_live(
            self, order: OrderRequest, exit_reason: str | None
        ) -> ApprovalRecord: ...
        def _creator_of(self, mint: str, state: LedgerState) -> str: ...
        def _creator_open(self, creator: str, state: LedgerState) -> bool: ...

    def _halt_row(
        self,
        *,
        reason: str,
        detail: str,
        equity: int,
        day_start: int,
        ts_utc: str,
        source: str,
        correlation_id: str,
    ) -> dict[str, Any]:
        return {
            "ts_utc": ts_utc,
            "source": source,
            "correlation_id": correlation_id,
            "idempotency_key": halt_key(reason, ts_utc[:10]),
            "type": "HaltSet",
            "payload": {
                "source": source,
                "reason": reason,
                "detail": detail,
                "equity_lamports": equity,
                "day_start_equity_lamports": day_start,
                "set_by": "risk_engine",
            },
        }

    def evaluate_halts(self, *, source: str = "paper", correlation_id: str = "desk") -> str | None:
        """Detect fresh daily-loss and drawdown breaches and append ``HaltSet``.

        Returns the breach reason (``daily_loss`` or ``drawdown``), ``HALT_ALREADY_ACTIVE``
        when a halt is already latched, or ``None`` when no breach is found.
        Raises ``LedgerInconsistent`` on a corrupt ledger and ``CorruptState`` when
        day-start equity is not positive.
        Never clears a latched halt itself: a ``daily_loss`` halt releases
        in the fold once the UTC day rolls past the day it was set, while
        every other halt stays latched until the human halt-clear path
        appends ``HaltCleared`` (R5).
        """
        self._store.verify()
        state = self._fold()
        if state.halt.active:
            return HALT_ALREADY_ACTIVE
        equity = self._equity_for_halts(state)
        return self._detect_breach(
            state, equity, ts_utc=self._now_ts(), source=source, correlation_id=correlation_id
        )

    def _equity_for_halts(self, state: LedgerState) -> int:
        if self._limits.daily_loss_basis == "realized":
            # Realized basis: day-start total equity moves only by PnL booked today. The
            # baseline (day_start_equity_lamports) is on this same basis: no PnL is realized
            # before the rollover that records it, so the two compare like with like.
            realized_equity = int(state.day_start_equity_lamports)
            return realized_equity + int(state.counters.realized_today_lamports)
        return int(equity_lamports(state))

    def _cleared_today(self, today: str) -> bool:
        """A human clear today suppresses re-detection for the rest of the day.

        The halt stays meaningful (a fresh day re-evaluates from the day-start
        baseline) while the clear stays effective (the same ongoing condition
        does not re-trip until tomorrow).
        """
        for event in self._store.read(limit=None):
            if event["type"] == "HaltCleared" and str(event.get("ts_utc", ""))[:10] == today:
                return True
        return False

    def _detect_breach(
        self,
        state: LedgerState,
        equity: int,
        *,
        ts_utc: str,
        source: str,
        correlation_id: str,
    ) -> str | None:
        if self._cleared_today(ts_utc[:10]):
            return None
        day_start = int(state.day_start_equity_lamports)
        peak = int(state.peak_equity_lamports)
        if day_start <= 0:
            raise CorruptState(
                f"daily-loss check failed: day-start equity is {day_start}; "
                "refusing to treat it as zero loss"
            )
        # Integer cross-multiplication: the loss in lamports over the day-start
        # baseline meets the halt fraction without any float ratio. Both halt
        # fractions are mode-resolved on the budget: the paper-only exemptions
        # (paper_daily_loss_halt_fraction, paper_drawdown_halt_fraction) apply
        # in paper mode only; live mode always reads the standing fields.
        loss_lamports = day_start - equity
        limit = Fraction(str(self._budget.daily_loss_halt_limit(self._mode)))
        drawdown_limit = float(self._budget.drawdown_halt_limit(self._mode))
        if loss_lamports * limit.denominator >= day_start * limit.numerator:
            with _suppress_integrity():
                self._store.append(
                    **self._halt_row(
                        reason="daily_loss",
                        detail=FLOOR_HALTED_DAILY,
                        equity=equity,
                        day_start=day_start,
                        ts_utc=ts_utc,
                        source=source,
                        correlation_id=correlation_id,
                    )
                )
            return "daily_loss"
        drawdown = (peak - equity) / peak if peak > 0 else 0.0
        if drawdown >= drawdown_limit:
            with _suppress_integrity():
                self._store.append(
                    **self._halt_row(
                        reason="drawdown",
                        detail=f"drawdown {drawdown:.4f} >= {drawdown_limit:.2f} of peak",
                        equity=equity,
                        day_start=day_start,
                        ts_utc=ts_utc,
                        source=source,
                        correlation_id=correlation_id,
                    )
                )
            return "drawdown"
        return None

    def _step_ledger_inconsistent(self, ctx: _StepCtx) -> None:
        ctx.mark("ledger_inconsistent")
        try:
            self._store.verify()
        except LedgerInconsistent as exc:
            with _suppress_integrity():
                self._store.append(
                    **self._halt_row(
                        reason="ledger_inconsistent",
                        detail=f"chain verify failed: {exc}",
                        equity=0,
                        day_start=0,
                        ts_utc=self._now_ts(),
                        source=ctx.source,
                        correlation_id=ctx.correlation_id,
                    )
                )
            raise _Fail("ledger_inconsistent", "chain verify failed") from exc

    def _step_kill_switch(self, ctx: _StepCtx) -> None:
        ctx.mark("kill_switch")
        if ctx.kill is not None:
            raise _Fail("kill_switch", f"source={ctx.kill[0]}")
        killed = ctx.strategy_id is not None and ctx.strategy_id in ctx.state.strategy_kills
        if ctx.is_buy and killed:
            raise _Fail("kill_switch", f"strategy_kill:{ctx.strategy_id}")

    def _step_halted(self, ctx: _StepCtx) -> None:
        ctx.mark("halted")
        if ctx.state.halt.active:
            raise _Fail("halted", f"reason={ctx.state.halt.reason}")

    def _step_breaker_open(self, ctx: _StepCtx) -> None:
        ctx.mark("breaker_open")
        # R62: a degraded reputation book fails closed for buys only. Exit
        # sells skip this step, and manual sells are not new entries, so
        # exits and kill-flatten still run while buys refuse.
        if ctx.is_buy and self._reputation is not None and self._reputation.degraded:
            self._write_reputation_escalation(ctx)
            raise _Fail("reputation_degraded", "reputation book degraded")
        if ctx.open_breakers:
            raise _Fail("breaker_open", f"breaker={sorted(ctx.open_breakers)[0]}")
        if ctx.order.mint in ctx.killed:
            raise _Fail("breaker_open", f"risk_kill:{ctx.order.mint}")
        if ctx.half_blocked:
            raise _Fail("breaker_open", "probe inflight")

    def _write_reputation_escalation(self, ctx: _StepCtx) -> None:
        """One Escalation per UTC day while the reputation book is degraded."""
        source = ctx.source if ctx.source in ("paper", "replay", "manual") else "paper"
        day = self._now_ts()[:10]
        with _suppress_integrity():
            self._store.append(
                ts_utc=self._now_ts(),
                source=source,
                correlation_id=ctx.correlation_id,
                idempotency_key=f"reputation-degraded|{day}",
                type="Escalation",
                payload={
                    "source": source,
                    "kind": "reputation_degraded",
                    "seat": "bot-02-risk",
                    "detail": "reputation book degraded: buys refused until restore or rebuild",
                },
            )

    def _step_live_gate(self, ctx: _StepCtx) -> None:
        ctx.mark("live_gate")
        if self._mode == "paper":
            return
        unmet = self._live_check() if self._live_check is not None else ["adapter_registered"]
        if unmet:
            raise _Fail("live_gate", f"unmet={','.join(unmet)}")

    def _step_approval_missing(self, ctx: _StepCtx) -> None:
        ctx.mark("approval_missing")
        if ctx.exit_reason in SYSTEM_EXIT_REASONS or self._autonomy == "autonomous-paper":
            ctx.approval = self._mint_autonomous(ctx.order, ctx.exit_reason)
            ctx.approval_id = ctx.approval.id
            return
        if ctx.source == "live" and ctx.is_exit_sell:
            auth = self._live_exit_auth(ctx)
            if not auth.authorized:
                raise _Fail("approval_missing", f"live exit not authorized: {auth.missing()}")
            ctx.approval = self._mint_autonomous_live(ctx.order, ctx.exit_reason)
            ctx.approval_id = ctx.approval.id
            return
        presented = ctx.order.approval_id
        approval = ctx.approvals.get(presented) if presented else None
        if approval is None or approval.ticket_id != ctx.order.ticket_id:
            raise _Fail("approval_missing", "no unconsumed approval for the presented id")
        ctx.approval = approval
        ctx.approval_id = approval.id

    def _live_exit_auth(self, ctx: _StepCtx) -> LiveExitAuthorization:
        """The LIV-15 verdict for one live exit: resolver AND the engine's own check.

        A missing resolver, a resolver error, a non-conforming return, or no
        open holding for the mint all refuse (fail-closed). Paper paths never
        reach this method: ``_step_approval_missing`` calls it only for live
        sources, and live behavior is byte-identical to before when no
        resolver is wired.
        """
        held = ctx.state.positions.get(ctx.order.mint)
        position_open = held is not None and held.token_units > 0
        resolver = getattr(self, "_live_exit_resolver", None)
        if resolver is None:
            return LiveExitAuthorization()
        try:
            auth = resolver(ctx.state, ctx.order, ctx.exit_reason, ctx.strategy_id)
        except Exception:
            return LiveExitAuthorization()
        if not isinstance(auth, LiveExitAuthorization):
            return LiveExitAuthorization()
        if not position_open:
            return LiveExitAuthorization(
                position_open=False,
                arm_valid=auth.arm_valid,
                verified=auth.verified,
                strategy_listed=auth.strategy_listed,
            )
        return auth

    def _step_approval_mismatch(self, ctx: _StepCtx) -> None:
        ctx.mark("approval_mismatch")
        approval = ctx.approval
        if approval is not None and approval.approved_by == "risk_engine":
            return
        names_other_rule = (
            approval is not None
            and approval.kind == "exit_rule"
            and ctx.exit_reason in RULE_EXIT_REASONS
            and approval.exit_rule_id != ctx.exit_reason
        )
        if names_other_rule:
            raise _Fail("approval_mismatch", "exit_rule approval names another rule")
        if approval is None or approval.kind not in ctx.wanted or not approval.matches(ctx.order):
            raise _Fail("approval_mismatch", "approval does not bind this order")

    def _step_seat_may_trade(self, ctx: _StepCtx) -> None:
        ctx.mark("seat_may_trade")
        approval = ctx.approval
        if (
            ctx.exit_reason == "kill_flatten"
            and approval is not None
            and approval.approved_by == "risk_engine"
        ):
            return
        acting = ctx.seat if ctx.seat is not None else calling_seat()
        if acting is None:
            raise _Fail("seat_may_trade", "no seat bound")
        if acting in self._observe_only:
            raise _Fail("seat_may_trade", f"seat observe-only: {acting}")
        if "bot-02-risk" in self._observe_only and ctx.is_buy:
            raise _Fail("seat_may_trade", "risk seat latched: buys off desk-wide")
        if "bot-06-exit" in self._observe_only and ctx.is_buy:
            # Open positions are unmanaged while EXIT is latched: no new entries, even before
            # its HaltSet is recorded.
            raise _Fail("seat_may_trade", "exit seat latched: buys off desk-wide")
        if ctx.is_buy and acting != BUY_SEAT:
            raise _Fail("seat_may_trade", f"buys only from {BUY_SEAT}")
        if not ctx.is_buy and acting != SELL_SEAT:
            raise _Fail("seat_may_trade", f"sells only from {SELL_SEAT}")

    def _step_max_trades_per_day(self, ctx: _StepCtx) -> None:
        ctx.mark("max_trades_per_day")
        trades = int(ctx.state.counters.trades_today)
        if trades >= int(self._budget.max_trades_per_day):
            raise _Fail("max_trades_per_day", f"trades_today={trades}")

    def _step_max_open_positions(self, ctx: _StepCtx) -> None:
        ctx.mark("max_open_positions")
        if not ctx.is_buy:
            return
        open_count = sum(1 for p in ctx.state.positions.values() if p.token_units > 0)
        if open_count >= int(self._budget.max_open_positions):
            raise _Fail("max_open_positions", f"open={open_count}")

    def _step_already_open(self, ctx: _StepCtx) -> None:
        ctx.mark("already_open")
        if not ctx.is_buy:
            return
        pos = ctx.state.positions.get(ctx.order.mint)
        if pos is not None and pos.token_units > 0:
            raise _Fail("already_open", f"mint={ctx.order.mint}")

    def _step_creator_already_open(self, ctx: _StepCtx) -> None:
        ctx.mark("creator_already_open")
        if not ctx.is_buy or not self._limits.one_position_per_creator:
            return
        mint_creator = ctx.creator or self._creator_of(ctx.order.mint, ctx.state)
        if mint_creator and self._creator_open(mint_creator, ctx.state):
            raise _Fail("creator_already_open", f"creator={mint_creator}")

    def _step_max_trade_fraction(self, ctx: _StepCtx) -> None:
        ctx.mark("max_trade_fraction")
        if not ctx.is_buy:
            return
        assert ctx.final_size is not None
        cap = int(self._budget.max_trade_fraction * ctx.equity)
        if ctx.final_size > cap:
            ctx.final_size = cap
            ctx.capped = True
            ctx.caps["max_trade_fraction"] = cap

    def _step_max_token_fraction(self, ctx: _StepCtx) -> None:
        ctx.mark("max_token_fraction")
        if not ctx.is_buy:
            return
        assert ctx.final_size is not None
        pos = ctx.state.positions.get(ctx.order.mint)
        if ctx.strategy_id is None:
            basis = int(pos.cost_basis_lamports) if pos is not None else 0
            cap = int(self._budget.max_token_fraction * ctx.equity) - basis
        else:
            # TODO(owner): the full fraction applies to each strategy; whether the cap divides
            # across strategies is open (index Finding 7).
            cap = strategy_cap(
                self._budget, ctx.equity, strategy_held_basis(pos, ctx.strategy_tickets)
            )
        if ctx.final_size > cap:
            if cap < int(self._limits.min_trade_lamports):
                raise _Fail("max_token_fraction", f"cap={cap} below minimum")
            ctx.final_size = cap
            ctx.capped = True
            ctx.caps["max_token_fraction"] = cap
        self._apply_strategy_slice(ctx)

    def _apply_strategy_slice(self, ctx: _StepCtx) -> None:
        """Cap an over-slice buy on this same row, or reject when the cap cannot hold.

        The slice check is config-gated off by default (RSK-01, G-01): with
        no enabled SliceConfig, or no strategy id, the row behaves exactly
        as before. Spent comes from ledger rows, never process memory.
        """
        config = getattr(self, "_slice_config", None)
        if config is None or not config.enabled or ctx.strategy_id is None:
            return
        assert ctx.final_size is not None
        spent = spent_from_ledger(self._store, ctx.strategy_id)
        room = config.cap_lamports(
            ctx.strategy_id, equity_lamports=ctx.equity, spent_lamports=spent
        )
        # Always record the slice room on this existing row so the verdict
        # is traceable even when an earlier cap already bound the size.
        ctx.caps["strategy_slice"] = room
        if ctx.final_size <= room:
            return
        if room < int(self._limits.min_trade_lamports):
            raise _Fail(
                "max_token_fraction",
                f"strategy={ctx.strategy_id} slice cap={room} below minimum",
            )
        ctx.final_size = room
        ctx.capped = True
        ctx.caps["strategy_slice"] = room

    def _step_daily_loss_halt(self, ctx: _StepCtx) -> None:
        ctx.mark("daily_loss_halt")
        breach = self._detect_breach(
            ctx.state,
            ctx.equity,
            ts_utc=self._now_ts(),
            source=ctx.source,
            correlation_id=ctx.correlation_id,
        )
        if breach == "daily_loss":
            raise _Fail("daily_loss_halt", FLOOR_HALTED_DAILY)

    def _step_drawdown_halt(self, ctx: _StepCtx) -> None:
        ctx.mark("drawdown_halt")
        state = self._fold()
        ctx.state = state
        ctx.equity = self._equity_for_halts(state)
        breach = self._detect_breach(
            state,
            ctx.equity,
            ts_utc=self._now_ts(),
            source=ctx.source,
            correlation_id=ctx.correlation_id,
        )
        if breach == "drawdown":
            raise _Fail("drawdown_halt", "drawdown halt")

    def _step_data_stale(self, ctx: _StepCtx) -> None:
        ctx.mark("data_stale")
        now = self._clock.now()
        limit = float(self._limits.mtm_interval_s)
        # Every held mint must carry a mark younger than the limit: a silent mint makes the
        # whole balance stale, however fresh the other mints are.
        for mint, pos in ctx.state.positions.items():
            if pos.token_units <= 0:
                continue
            if not pos.last_mtm_ts_utc:
                raise _Fail("data_stale", f"mint={mint} no MarkToMarket yet")
            age = now - parse_ts_utc(pos.last_mtm_ts_utc)
            if age > limit:
                raise _Fail("data_stale", f"mint={mint} mtm age {age:.1f}s")

    def _step_size_too_small(self, ctx: _StepCtx) -> None:
        ctx.mark("size_too_small")
        if not ctx.is_buy:
            return
        assert ctx.final_size is not None
        if ctx.final_size < int(self._limits.min_trade_lamports):
            raise _Fail("size_too_small", f"size={ctx.final_size}")

    def _step_below_liquidity_floor(self, ctx: _StepCtx) -> None:
        ctx.mark("below_liquidity_floor")
        if not ctx.is_buy:
            return
        assert ctx.final_size is not None
        reserves = self._get_reserves(ctx.order.mint) if self._get_reserves else None
        if reserves is None:
            raise _Fail("below_liquidity_floor", "no curve reserves")
        floor = int(self._budget.liquidity_floor_multiple) * ctx.final_size
        if reserves[0] < floor:
            raise _Fail("below_liquidity_floor", f"S0={reserves[0]} floor={floor}")
