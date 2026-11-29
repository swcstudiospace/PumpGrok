"""Slice 1, ported to 18-05: LiveAdapter gate/arm/send behaviour, fakes only.

The gate and arm are faked open for the happy paths; in every real
configuration the LiveGate still refuses (the entry rows stay unmet and
this adapter is registered nowhere). The signer is the real 18-05
``SignerClient`` over a fake IPC transport and a recording SIGNED-row
sink; the sink records the ledger state at persist time so the
SIGNED-before-send order is asserted, not assumed.
"""

from __future__ import annotations

import base64
import struct
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from solders.hash import Hash
from solders.instruction import AccountMeta, Instruction
from solders.keypair import Keypair
from solders.message import MessageV0
from solders.pubkey import Pubkey
from solders.signature import Signature
from solders.system_program import TransferParams, transfer
from solders.transaction import VersionedTransaction

from pumpgrok.config.settings import Settings
from pumpgrok.core.adapter import FillStatus, OrderRequest, Position, Quote, Side
from pumpgrok.core.errors import LiveGateError
from pumpgrok.core.ids import IdFactory
from pumpgrok.core.signer_protocol import SendOutcome
from pumpgrok.execution.live.adapter import FillRepresentationError, LiveAdapter
from pumpgrok.execution.live.arm import ArmRecord, create_arm
from pumpgrok.execution.live.signer_client import IpcResponse, SignerClient, SignerFrame
from pumpgrok.execution.live.tx_builder import SOL_MINT
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import FixtureClock
from pumpgrok.replay.rng import make_rng

EPOCH_START = 1767225600.0  # 2026-01-01T00:00:00Z
NOW = datetime(2026, 1, 1, tzinfo=UTC)
AMOUNT = 200_000_000
TOKEN_PROGRAM = Pubkey.from_string(
    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",  # pragma: allowlist secret: public program id
)
FAKE_REF = "5FakeSignatureRefForTests1111111111111111111111111111"


def _settings() -> Settings:
    return Settings(
        mode="live",
        wallet={"allowlist": []},
        live={"notional_cap_lamports": 1_000_000_000},
    )


def _swap_b64(mint_out: Pubkey) -> str:
    """Unsigned swap-shaped tx: system transfer of AMOUNT + checked token transfer."""
    payer = Keypair().pubkey()
    pool = Keypair().pubkey()
    ata_in = Keypair().pubkey()
    ata_out = Keypair().pubkey()
    checked = Instruction(
        TOKEN_PROGRAM,
        bytes([12]) + struct.pack("<Q", AMOUNT) + bytes([6]),
        [
            AccountMeta(ata_in, False, True),
            AccountMeta(mint_out, False, False),
            AccountMeta(ata_out, False, True),
            AccountMeta(payer, True, False),
        ],
    )
    sol_checked = Instruction(
        TOKEN_PROGRAM,
        bytes([12]) + struct.pack("<Q", 0) + bytes([9]),
        [
            AccountMeta(ata_out, False, True),
            AccountMeta(Pubkey.from_string(SOL_MINT), False, False),
            AccountMeta(ata_in, False, True),
            AccountMeta(payer, True, False),
        ],
    )
    message = MessageV0.try_compile(
        payer,
        [
            transfer(TransferParams(from_pubkey=payer, to_pubkey=pool, lamports=AMOUNT)),
            checked,
            sol_checked,
        ],
        [],
        Hash.default(),
    )
    tx = VersionedTransaction.populate(message, [Signature.default()])
    return base64.b64encode(bytes(tx)).decode("ascii")


class _FakeGate:
    def __init__(self, unmet: list[str]) -> None:
        self._unmet = unmet

    def check(self, *, now: str) -> list[str]:
        _ = now
        return list(self._unmet)


class _FakeTransport:
    """IPC transport fake: records frames, replies with a fixed outcome.

    The reply echoes the frame's transaction bytes as the signed return so
    the client's final-bytes verification passes, exactly as a conforming
    signer service would for policy-approved bytes.
    """

    def __init__(self, events: list[tuple[str, str]], *, outcome: SendOutcome) -> None:
        self._events = events
        self._outcome = outcome
        self.frames: list[SignerFrame] = []

    def send_frame(self, frame: SignerFrame) -> IpcResponse:
        self.frames.append(frame)
        self._events.append(("send", frame.signed_row_id))
        return IpcResponse(outcome=self._outcome, signed_bytes=frame.transaction_b64, ref=FAKE_REF)


class _RecordingSink:
    """SIGNED-row sink fake: records persists and the ledger rows visible then."""

    def __init__(self, events: list[tuple[str, str]], store: LedgerStore) -> None:
        self._events = events
        self._store = store
        self.persisted: list[str] = []
        self.row_types_at_persist: list[str] = []

    def persist_signed(self, row_id: str, payload: Mapping[str, Any]) -> None:
        _ = payload
        self.persisted.append(row_id)
        self._events.append(("persist", row_id))
        self.row_types_at_persist = [row["type"] for row in self._store.read(limit=None)]


class _SignerHarness:
    """A real 18-05 SignerClient over the fake transport and sink."""

    def __init__(self, store: LedgerStore, *, outcome: SendOutcome) -> None:
        self.events: list[tuple[str, str]] = []
        self.transport = _FakeTransport(self.events, outcome=outcome)
        self.sink = _RecordingSink(self.events, store)
        self.client = SignerClient(transport=self.transport, sink=self.sink)


class _FakeReader:
    def positions(self, mint: str | None = None) -> Sequence[Position]:
        _ = mint
        return ()

    def cash_lamports(self) -> int:
        return 123

    def equity_lamports(self) -> int:
        return 456


def _adapter(
    tmp_path: Path,
    *,
    unmet: list[str] | None = None,
    arm: ArmRecord | None = None,
    outcome: SendOutcome = SendOutcome.UNKNOWN,
    mint_out: Pubkey | None = None,
) -> tuple[LiveAdapter, LedgerStore, _SignerHarness]:
    clock = FixtureClock(start=EPOCH_START)
    ids = IdFactory(clock, make_rng())
    store = LedgerStore(tmp_path / "ledger.sqlite")
    harness = _SignerHarness(store, outcome=outcome)
    settings = _settings()
    record = arm
    if record is None and unmet is None:
        record = create_arm(settings=settings, now=NOW, scopes=[("strat-a", "a" * 64)])
    swap = _swap_b64(mint_out or Keypair().pubkey())
    adapter = LiveAdapter(
        gate=_FakeGate(unmet or []),
        ledger=store,
        clock=clock,
        ids=ids,
        settings=settings,
        arm_provider=lambda: record,
        signer=harness.client,
        blockhash_attestation=lambda built: ("slot-9", "signer"),
        swap_source=lambda request: swap,
        account_reader=_FakeReader(),
        strategy_id="strat-a",
        params_hash="a" * 64,
    )
    return adapter, store, harness


def _request(ids_seed: IdFactory, mint: str) -> OrderRequest:
    return OrderRequest(
        ticket_id="SOL-20260101-001",
        mint=mint,
        side=Side.BUY,
        decision_id=ids_seed.ulid(),
        size_lamports=AMOUNT,
        max_slippage_bps=300,
        approval_id=f"apr-{ids_seed.ulid()}",
        correlation_id=ids_seed.ulid(),
    )


def _ids() -> IdFactory:
    return IdFactory(FixtureClock(start=EPOCH_START), make_rng())


@pytest.mark.asyncio
async def test_place_refuses_when_gate_closed(tmp_path: Path) -> None:
    adapter, store, harness = _adapter(tmp_path, unmet=["adapter_registered", "no_active_stop"])
    with pytest.raises(LiveGateError) as caught:
        await adapter.place(_request(_ids(), str(Keypair().pubkey())))
    assert caught.value.fields.get("unmet") == ["adapter_registered", "no_active_stop"]
    assert harness.transport.frames == []
    assert harness.sink.persisted == []
    rows = store.read(limit=None)
    assert [row["type"] for row in rows] == ["LiveWriteAttempted"]


@pytest.mark.asyncio
async def test_place_refuses_without_arm_record(tmp_path: Path) -> None:
    # unmet=[] opens the fake gate; record stays None because unmet is not None.
    adapter, store, harness = _adapter(tmp_path, unmet=[])
    with pytest.raises(LiveGateError):
        await adapter.place(_request(_ids(), str(Keypair().pubkey())))
    assert harness.transport.frames == []
    assert harness.sink.persisted == []
    rows = store.read(limit=None)
    assert [row["type"] for row in rows] == ["OrderRejected"]
    assert rows[0]["payload"]["reason"] == "arm_record"


@pytest.mark.asyncio
async def test_place_unknown_outcome_writes_signed_row_before_submit(tmp_path: Path) -> None:
    mint_out = Keypair().pubkey()
    adapter, store, harness = _adapter(tmp_path, outcome=SendOutcome.UNKNOWN, mint_out=mint_out)
    fill = await adapter.place(_request(_ids(), str(mint_out)))
    assert fill.status is FillStatus.UNKNOWN
    assert "reconcile by signature" in (fill.reason or "")
    # Exactly one frame, and the durable OrderPlaced row existed before the
    # client persisted the SIGNED row and sent it (SEND_ORDER).
    assert len(harness.transport.frames) == 1
    frame = harness.transport.frames[0]
    assert frame.signed_row_id.startswith("signed:")
    assert harness.sink.persisted == [frame.signed_row_id]
    assert harness.sink.row_types_at_persist == ["OrderPlaced"]
    assert harness.events == [("persist", frame.signed_row_id), ("send", frame.signed_row_id)]
    # Core constraint (Slice 1 finding): Fill.venue_tx_ref admits only the
    # dry_run: pattern, so the UNKNOWN fill carries a local dry_run ref.
    assert fill.venue_tx_ref.startswith("dry_run:")
    assert fill.filled_lamports == 0
    assert [row["type"] for row in store.read(limit=None)] == ["OrderPlaced"]


@pytest.mark.asyncio
async def test_place_failed_outcome_returns_rejected_fill(tmp_path: Path) -> None:
    mint_out = Keypair().pubkey()
    adapter, _store, harness = _adapter(tmp_path, outcome=SendOutcome.FAILED, mint_out=mint_out)
    fill = await adapter.place(_request(_ids(), str(mint_out)))
    assert fill.status is FillStatus.REJECTED
    assert len(harness.transport.frames) == 1


@pytest.mark.asyncio
async def test_place_confirmed_outcome_hits_venue_tx_ref_constraint(tmp_path: Path) -> None:
    mint_out = Keypair().pubkey()
    adapter, _store, harness = _adapter(tmp_path, outcome=SendOutcome.CONFIRMED, mint_out=mint_out)
    with pytest.raises(FillRepresentationError) as caught:
        await adapter.place(_request(_ids(), str(mint_out)))
    # The send happened (SIGNED row first, one frame), but a real signature
    # cannot be stored in Fill.venue_tx_ref under the current core pattern.
    assert "venue_tx_ref" in str(caught.value)
    assert caught.value.fields.get("ref") == FAKE_REF
    assert len(harness.transport.frames) == 1
    assert harness.sink.row_types_at_persist == ["OrderPlaced"]


@pytest.mark.asyncio
async def test_reads_delegate_to_injected_reader(tmp_path: Path) -> None:
    adapter, _store, _harness = _adapter(tmp_path)
    assert adapter.cash_lamports() == 123
    assert adapter.equity_lamports() == 456
    assert await adapter.positions() == ()
    assert await adapter.cancel("x", "SOL-20260101-001", "y") is False


@pytest.mark.asyncio
async def test_quote_delegates_to_injected_source(tmp_path: Path) -> None:
    adapter, _store, _harness = _adapter(tmp_path)

    async def fake_quote(input_mint: str, output_mint: str, amount: int, slippage: int) -> Quote:
        return Quote(
            quote_id="q-1",
            in_amount=amount,
            out_amount=amount * 2,
            other_amount_threshold=amount,
            price_impact_pct=Decimal(0),
            route_plan=[],
            context_slot=None,
            source="jupiter",
            expires_at=datetime(2026, 1, 1, 1, tzinfo=UTC),
        )

    adapter._quote_source = fake_quote  # test seam: inject the quote source
    quote = await adapter.quote(SOL_MINT, str(Keypair().pubkey()), 10, 300)
    assert quote.out_amount == 20
