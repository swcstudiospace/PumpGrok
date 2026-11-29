"""LiveAdapter (Slice 1): the ExecutionAdapter implementation behind the gate.

This class is deliberately NOT registered anywhere: ``execution/live/registry.py``
names only the segregated signer client, no factory builds this class, and the
``LiveGate`` still refuses in every real configuration (the mode, paper-window,
allowlist, cap, confirmation and stop rows stay unmet), so ``place`` refuses
with the gate's unmet list. The class exists so the send path has a reviewed
shape before any invariant amendment is proposed:

- ``place`` checks the gate first (mirroring ``LiveAdapterStub``: a
  ``LiveWriteAttempted`` ledger row, then ``LiveGateError`` listing every
  unmet precondition);
- then requires a verified arm record (``execution/live/arm.py``) bound to the
  current settings and the armed (strategy, params) scope;
- then builds and validates the transaction via ``tx_builder``;
- then appends the durable pre-send ledger row (``OrderPlaced``) before
  ``SignerClient.submit`` runs, so the row exists before the client persists
  the SIGNED row through its sink and emits the one signer frame — the
  SEND_ORDER order. Ledger rows use source ``manual``, mirroring
  ``LiveAdapterStub``: the store envelope admits only
  ``manual | paper | replay`` today, so a ``live``-source row cannot even be
  appended (Slice 1 finding);
- then maps the signer outcome: a desk-side refusal before IPC
  (``PolicyRefusalError`` / ``SignedRowMismatchError``) -> a REJECTED fill;
  ``FAILED`` -> a REJECTED fill; ``UNKNOWN`` -> an UNKNOWN fill (never
  retried); a ``FinalBytesMismatchError`` -> an UNKNOWN fill (the frame went
  out but the signed return cannot be trusted); and ``CONFIRMED`` ->
  ``FillRepresentationError``, because core ``Fill.venue_tx_ref`` only admits
  the ``dry_run:`` pattern and a real venue signature cannot be represented
  without changing core types (Slice 1 finding; the core type is
  intentionally untouched).

Reads (quote / positions / cash / equity) delegate to injected callables so
this module imports no network client; without a wired source they raise
``NotYetImplemented`` rather than fabricating data. Operator wiring note: the
registry factory builds the 18-05 ``SignerClient`` from an IPC transport and
a SIGNED-row sink; this adapter builds the ``SignerFrame`` from the
``tx_builder`` instruction projections (the ``program`` / ``name`` keys).
The frame's blockhash slot and source come from an injected attestation
callable (the signer-owned blockhash service in production); without one,
``place`` raises ``NotYetImplemented`` rather than inventing a slot.
``token2022_destinations`` is left empty: the builder's projections carry
token accounts, not wallet/ATA pairs, and the signer stays authoritative
for that policy rule.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, ClassVar, Protocol

from pumpgrok.core.adapter import (
    ExecutionMode,
    Fill,
    FillStatus,
    OrderRequest,
    Position,
    Quote,
    Side,
    SimulationResult,
)
from pumpgrok.core.errors import LiveGateError, NotYetImplemented, PumpgrokError
from pumpgrok.core.idempotency import canonical_json, derive_idempotency_key
from pumpgrok.core.ids import CorrelationId, IdFactory, ambient_correlation
from pumpgrok.core.signer_protocol import SendOutcome, SendRequest, SendResult
from pumpgrok.execution.live.arm import ArmRecord
from pumpgrok.execution.live.arm import verify as verify_arm
from pumpgrok.execution.live.signer_client import (
    FinalBytesMismatchError,
    Instruction,
    PolicyRefusalError,
    SignedRowMismatchError,
    SignerFrame,
)
from pumpgrok.execution.live.tx_builder import SOL_MINT, BuiltTransaction, build_transaction
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.logging.json import current_seat
from pumpgrok.replay.clock import Clock

log = logging.getLogger(__name__)
ADAPTER_NAME = "LiveAdapter"
FALLBACK_SEAT = "desk"


class FillRepresentationError(PumpgrokError):
    """A confirmed live fill cannot be represented by core ``Fill`` in this slice."""

    code = "live_fill_representation"


class GateLike(Protocol):
    """The gate surface the adapter needs (``LiveGate`` satisfies it)."""

    def check(self, *, now: str) -> list[str]: ...


class SignerLike(Protocol):
    """The signer-client surface the adapter drives (18-05 ``SignerClient``)."""

    @property
    def max_retries(self) -> int: ...

    def submit(self, request: SendRequest, frame: SignerFrame) -> SendResult: ...


class AccountReaderLike(Protocol):
    """Injected read-only account view (RPC-shaped; faked in tests)."""

    def positions(self, mint: str | None = None) -> Sequence[Position]: ...

    def cash_lamports(self) -> int: ...

    def equity_lamports(self) -> int: ...


QuoteSource = Callable[[str, str, int, int], Awaitable[Quote]]
SimulatorSource = Callable[..., Awaitable[SimulationResult]]
SwapSource = Callable[[OrderRequest], str]
ArmProvider = Callable[[], ArmRecord | None]
#: Attests the (slot, source) of the built transaction's blockhash for the
#: signer frame. The source must be the signer-owned blockhash service for
#: the frame to pass the client's signer-owned-blockhash precheck.
BlockhashAttestation = Callable[[BuiltTransaction], tuple[str, str]]


class LiveAdapter:
    """Gate-first live adapter; unregistered and unreachable in this release."""

    mode: ClassVar[ExecutionMode] = ExecutionMode.LIVE
    venue: ClassVar[str] = "jupiter"

    def __init__(
        self,
        *,
        gate: GateLike,
        ledger: LedgerStore,
        clock: Clock,
        ids: IdFactory,
        settings: Any,
        arm_provider: ArmProvider,
        signer: SignerLike,
        blockhash_attestation: BlockhashAttestation | None = None,
        swap_source: SwapSource | None = None,
        quote_source: QuoteSource | None = None,
        simulator: SimulatorSource | None = None,
        account_reader: AccountReaderLike | None = None,
        strategy_id: str | None = None,
        params_hash: str | None = None,
    ) -> None:
        self._gate = gate
        self._ledger = ledger
        self._clock = clock
        self._ids = ids
        self._settings = settings
        self._arm_provider = arm_provider
        self._signer = signer
        self._blockhash_attestation = blockhash_attestation
        self._swap_source = swap_source
        self._quote_source = quote_source
        self._simulator = simulator
        self._account_reader = account_reader
        self._strategy_id = strategy_id
        self._params_hash = params_hash

    # -- reads -------------------------------------------------------------

    async def quote(
        self, input_mint: str, output_mint: str, amount: int, slippage_bps: int
    ) -> Quote:
        if self._quote_source is None:
            raise NotYetImplemented("live quote source is not wired in this slice")
        return await self._quote_source(input_mint, output_mint, amount, slippage_bps)

    async def simulate(
        self,
        *,
        mint: str,
        side: Side,
        size_lamports: int | None,
        token_units: int | None,
    ) -> SimulationResult:
        if self._simulator is None:
            raise NotYetImplemented("live simulator is not wired in this slice")
        return await self._simulator(
            mint=mint, side=side, size_lamports=size_lamports, token_units=token_units
        )

    async def positions(self, mint: str | None = None) -> Sequence[Position]:
        if self._account_reader is None:
            raise NotYetImplemented("live account reader is not wired in this slice")
        return self._account_reader.positions(mint)

    def cash_lamports(self) -> int:
        if self._account_reader is None:
            raise NotYetImplemented("live account reader is not wired in this slice")
        return self._account_reader.cash_lamports()

    def equity_lamports(self) -> int:
        if self._account_reader is None:
            raise NotYetImplemented("live account reader is not wired in this slice")
        return self._account_reader.equity_lamports()

    async def cancel(self, order_id: str, ticket_id: str, decision_id: str) -> bool:
        """Always False: a submitted live order is single-send and cannot be cancelled."""
        _ = (order_id, ticket_id, decision_id)
        return False

    # -- the send path -----------------------------------------------------

    async def place(self, request: OrderRequest) -> Fill:
        unmet = self._gate.check(now=self._clock.utc_iso())
        if unmet:
            self._refuse_gate(unmet)
        self._require_arm(request)
        if self._swap_source is None:
            raise NotYetImplemented("live swap source is not wired in this slice")
        built = self._build(request)
        return self._send(request, built)

    def _refuse_gate(self, unmet: list[str]) -> None:
        attempt = self._ids.ulid()
        correlation = ambient_correlation() or CorrelationId(attempt)
        self._ledger.append(
            ts_utc=self._clock.utc_iso(),
            source="manual",
            correlation_id=str(correlation),
            idempotency_key=derive_idempotency_key(
                "live_adapter", current_seat() or FALLBACK_SEAT, {"unmet": unmet}, scope=attempt
            ),
            type="LiveWriteAttempted",
            payload={
                "source": "manual",
                "adapter": ADAPTER_NAME,
                "method": "place",
                "caller_seat": current_seat() or FALLBACK_SEAT,
                "gate_result_json": canonical_json({"unmet": unmet}),
                "stack_hash": "",
            },
        )
        raise LiveGateError(
            f"live place refused: unmet preconditions: {', '.join(unmet)}",
            unmet=unmet,
            method="place",
        )

    def _require_arm(self, request: OrderRequest) -> None:
        record = self._arm_provider()
        now = datetime.fromtimestamp(self._clock.now(), tz=UTC)
        if record is None:
            ok, reason = False, "no arm record is available"
        else:
            ok, reason = verify_arm(
                record,
                self._settings,
                now,
                strategy_id=self._strategy_id,
                params_hash=self._params_hash,
            )
        if ok:
            return
        order_id = self._ids.ulid()
        self._ledger.append(
            ts_utc=self._clock.utc_iso(),
            source="manual",
            correlation_id=request.correlation_id,
            idempotency_key=derive_idempotency_key(
                "live_adapter", "arm", {"decision": request.decision_id}, scope=order_id
            ),
            type="OrderRejected",
            payload={
                "source": "manual",
                "order_id": order_id,
                "decision_id": request.decision_id,
                "reason": "arm_record",
                "detail": reason,
                "stage": "ACCEPTED",
            },
        )
        raise LiveGateError(
            f"live place refused: arm record does not verify: {reason}",
            unmet=["arm_record"],
            method="place",
        )

    def _build(self, request: OrderRequest) -> BuiltTransaction:
        assert self._swap_source is not None  # guarded by place()
        if request.side is Side.BUY:
            input_mint, output_mint = SOL_MINT, request.mint
            amount = request.size_lamports
        else:
            input_mint, output_mint = request.mint, SOL_MINT
            amount = (
                request.token_units if request.token_units is not None else request.size_lamports
            )
        return build_transaction(
            swap_transaction_b64=self._swap_source(request),
            expected_input_mint=input_mint,
            expected_output_mint=output_mint,
            expected_amount_lamports=amount,
        )

    def _send(self, request: OrderRequest, built: BuiltTransaction) -> Fill:
        if self._blockhash_attestation is None:
            raise NotYetImplemented("live blockhash attestation is not wired in this slice")
        blockhash_slot, blockhash_source = self._blockhash_attestation(built)
        order_id = self._ids.ulid()
        signed_row_id = f"signed:{order_id}"
        # The durable pre-send row: appended (and, with the store's FULL
        # synchronous mode, fsynced) before SignerClient.submit persists
        # the SIGNED row through its sink and emits the one signer frame.
        # That is the SEND_ORDER order, with the desk ledger row ahead of
        # both the sink persist and the send.
        row = self._ledger.append(
            ts_utc=self._clock.utc_iso(),
            source="manual",
            correlation_id=request.correlation_id,
            idempotency_key=derive_idempotency_key(
                "live_adapter", "signed", {"decision": request.decision_id}, scope=order_id
            ),
            type="OrderPlaced",
            payload={
                "source": "manual",
                "order_id": order_id,
                "decision_id": request.decision_id,
                "ticket_id": request.ticket_id,
                "side": str(request.side),
                "mint": request.mint,
                "slippage_bps": request.max_slippage_bps,
                "size_lamports": request.size_lamports,
                "token_units": request.token_units,
                "quote_json": canonical_json(
                    {
                        "signed_row_id": signed_row_id,
                        "tx_sha256": hashlib.sha256(built.raw).hexdigest(),
                    }
                ),
                "approval_json": canonical_json({"approval_id": request.approval_id}),
                "risk_json": canonical_json({"arm": "verified"}),
                "seat": current_seat() or FALLBACK_SEAT,
            },
        )
        seq = int(row["seq"])
        frame = SignerFrame(
            signed_row_id=signed_row_id,
            instructions=tuple(
                Instruction(program=str(item["program"]), name=str(item["name"]))
                for item in built.instructions
            ),
            transaction_b64=built.transaction_b64,
            blockhash_slot=blockhash_slot,
            blockhash_source=blockhash_source,
        )
        try:
            result = self._signer.submit(
                SendRequest(signed_row_id=signed_row_id, transaction_b64=built.transaction_b64),
                frame,
            )
        except FinalBytesMismatchError as exc:
            # The frame went out, but the signed return differs from the
            # policy-approved bytes: the outcome cannot be trusted, so it
            # is UNKNOWN and never retried.
            return self._fill(
                request,
                order_id,
                seq,
                FillStatus.UNKNOWN,
                f"signer final-bytes mismatch ({exc}); outcome unknown",
            )
        except (PolicyRefusalError, SignedRowMismatchError) as exc:
            # Refused before IPC (desk precheck or row mismatch): no frame
            # left the desk, so the order is simply rejected.
            return self._fill(request, order_id, seq, FillStatus.REJECTED, str(exc))
        except Exception as exc:  # connection/IPC ambiguity: outcome is UNKNOWN, never retry
            return self._fill(
                request,
                order_id,
                seq,
                FillStatus.UNKNOWN,
                f"signer transport failed ({type(exc).__name__}); outcome unknown",
            )
        if result.outcome is SendOutcome.CONFIRMED:
            raise FillRepresentationError(
                "signer confirmed the send with ref "
                f"{result.ref!r}, but core Fill.venue_tx_ref only accepts the "
                "dry_run: pattern, so a confirmed live fill cannot be "
                "represented without changing core types (Slice 1 finding)",
                ref=result.ref,
                signed_row_id=signed_row_id,
            )
        if result.outcome is SendOutcome.FAILED:
            return self._fill(
                request, order_id, seq, FillStatus.REJECTED, f"signer failed: {result.ref}"
            )
        return self._fill(
            request,
            order_id,
            seq,
            FillStatus.UNKNOWN,
            f"UNKNOWN RESULT - reconcile by signature (ref {result.ref!r})",
        )

    def _fill(
        self, request: OrderRequest, order_id: str, ledger_seq: int, status: FillStatus, reason: str
    ) -> Fill:
        """Assemble a non-filled Fill.

        ``venue_tx_ref`` carries a local ``dry_run:`` ULID because the core
        pattern admits nothing else; the reason string states the real
        outcome, and no venue signature is ever written into that field.
        """
        return Fill(
            order_id=order_id,
            decision_id=request.decision_id,
            status=status,
            venue_tx_ref=f"dry_run:{self._ids.ulid()}",
            filled_lamports=0,
            filled_units=0,
            filled_fraction=Decimal(0),
            price_avg=Decimal(0),
            realised_slippage_bps=0,
            venue_fee_lamports=0,
            network_cost_lamports=0,
            route="jupiter",
            ledger_seq=ledger_seq,
            reason=reason,
        )
