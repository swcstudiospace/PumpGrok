"""Slice 1/3: tx_builder decodes and validates unsigned versioned transactions.

Fixtures are constructed locally with the venue SDK (``solders``) — never
the network. Since the owner-approved INV-S-01 amendment of 2026-11-29 the
builder itself decodes with the same SDK, so these tests assert the
builder's behaviour directly against the known fixture parties instead of
cross-checking two decoders.
"""

from __future__ import annotations

import base64
import struct

import pytest
from solders.address_lookup_table_account import AddressLookupTableAccount
from solders.hash import Hash
from solders.instruction import AccountMeta, Instruction
from solders.keypair import Keypair
from solders.message import MessageV0
from solders.pubkey import Pubkey
from solders.signature import Signature
from solders.system_program import TransferParams, transfer
from solders.transaction import VersionedTransaction

from pumpgrok.execution.live.tx_builder import (
    SOL_MINT,
    TxAlreadySignedError,
    TxAmountMismatchError,
    TxLookupTableError,
    TxMalformedError,
    TxMintMismatchError,
    build_transaction,
)

TOKEN_PROGRAM = Pubkey.from_string(
    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",  # pragma: allowlist secret: public program id
)
AMOUNT = 200_000_000


def _transfer_checked(
    program: Pubkey,
    source: Pubkey,
    mint: Pubkey,
    dest: Pubkey,
    amount: int,
    authority: Pubkey,
) -> Instruction:
    """One SPL transferChecked instruction (discriminator 12)."""
    data = bytes([12]) + struct.pack("<Q", amount) + bytes([6])
    accounts = [
        AccountMeta(source, False, True),
        AccountMeta(mint, False, False),
        AccountMeta(dest, False, True),
        AccountMeta(authority, True, False),
    ]
    return Instruction(program, data, accounts)


def _swap_like_tx(*, signed: bool = False, lookups: list | None = None) -> tuple[str, dict]:
    """A synthetic swap-shaped v0 transaction: SOL transfer in, token transfer out.

    Returns the base64 transaction and the parties/mints used, as strings.
    """
    payer = Keypair().pubkey()
    pool = Keypair().pubkey()
    mint_in = Pubkey.from_string(SOL_MINT)
    mint_out = Keypair().pubkey()
    ata_in = Keypair().pubkey()
    ata_out = Keypair().pubkey()
    instructions = [
        transfer(TransferParams(from_pubkey=payer, to_pubkey=pool, lamports=AMOUNT)),
        _transfer_checked(TOKEN_PROGRAM, ata_in, mint_out, ata_out, AMOUNT, payer),
    ]
    # Make the input mint an explicit account key via a zero-amount checked
    # transfer naming it, so mint reference checks have something to find.
    instructions.append(_transfer_checked(TOKEN_PROGRAM, ata_out, mint_in, ata_in, 0, payer))
    message = MessageV0.try_compile(payer, instructions, lookups or [], Hash.default())
    signature = Signature.from_bytes(bytes([9] * 64)) if signed else Signature.default()
    tx = VersionedTransaction.populate(message, [signature])
    parties = {
        "payer": str(payer),
        "pool": str(pool),
        "mint_in": str(mint_in),
        "mint_out": str(mint_out),
        "ata_in": str(ata_in),
        "ata_out": str(ata_out),
    }
    return base64.b64encode(bytes(tx)).decode("ascii"), parties


def test_builds_and_describes_instructions() -> None:
    b64, parties = _swap_like_tx()
    built = build_transaction(
        swap_transaction_b64=b64,
        expected_input_mint=parties["mint_in"],
        expected_output_mint=parties["mint_out"],
        expected_amount_lamports=AMOUNT,
    )
    assert built.version == 0
    assert built.fee_payer == parties["payer"]
    first, second = built.instructions[0], built.instructions[1]
    assert first == {
        "program": "system",
        "name": "transfer",
        "source": parties["payer"],
        "destination": parties["pool"],
        "amount_lamports": AMOUNT,
    }
    assert second["program"] == "spl-token"
    assert second["name"] == "transfer"
    assert second["source"] == parties["ata_in"]
    assert second["destination"] == parties["ata_out"]
    assert second["amount_lamports"] == AMOUNT


def test_builder_reports_fixture_parties_and_blockhash() -> None:
    b64, parties = _swap_like_tx()
    built = build_transaction(
        swap_transaction_b64=b64,
        expected_input_mint=SOL_MINT,
        expected_output_mint=parties["mint_out"],
    )
    # The fixture message names the payer first, then every account the two
    # transfers and the mint-naming checked transfer touch.
    assert built.account_keys[0] == parties["payer"]
    for key in ("pool", "ata_in", "ata_out"):
        assert parties[key] in built.account_keys
    assert built.recent_blockhash == str(Hash.default())
    assert len(built.instructions) == 3


def test_rejects_non_base64() -> None:
    with pytest.raises(TxMalformedError):
        build_transaction(
            swap_transaction_b64="!!! not base64 !!!",
            expected_input_mint=SOL_MINT,
            expected_output_mint=SOL_MINT,
        )


def test_rejects_truncated_bytes() -> None:
    b64, parties = _swap_like_tx()
    raw = base64.b64decode(b64)
    truncated = base64.b64encode(raw[: len(raw) // 2]).decode("ascii")
    with pytest.raises(TxMalformedError):
        build_transaction(
            swap_transaction_b64=truncated,
            expected_input_mint=parties["mint_in"],
            expected_output_mint=parties["mint_out"],
        )


def test_rejects_trailing_garbage() -> None:
    b64, parties = _swap_like_tx()
    raw = base64.b64decode(b64) + b"\x00"
    with pytest.raises(TxMalformedError):
        build_transaction(
            swap_transaction_b64=base64.b64encode(raw).decode("ascii"),
            expected_input_mint=parties["mint_in"],
            expected_output_mint=parties["mint_out"],
        )


def test_rejects_already_signed() -> None:
    b64, parties = _swap_like_tx(signed=True)
    with pytest.raises(TxAlreadySignedError):
        build_transaction(
            swap_transaction_b64=b64,
            expected_input_mint=parties["mint_in"],
            expected_output_mint=parties["mint_out"],
        )


def test_rejects_wrong_output_mint() -> None:
    b64, parties = _swap_like_tx()
    stranger = str(Keypair().pubkey())
    with pytest.raises(TxMintMismatchError):
        build_transaction(
            swap_transaction_b64=b64,
            expected_input_mint=parties["mint_in"],
            expected_output_mint=stranger,
        )


def test_rejects_amount_mismatch() -> None:
    b64, parties = _swap_like_tx()
    with pytest.raises(TxAmountMismatchError):
        build_transaction(
            swap_transaction_b64=b64,
            expected_input_mint=parties["mint_in"],
            expected_output_mint=parties["mint_out"],
            expected_amount_lamports=AMOUNT + 1,
        )


def test_rejects_lookup_table_transaction() -> None:
    payer = Keypair().pubkey()
    dest = Keypair().pubkey()
    instruction = transfer(TransferParams(from_pubkey=payer, to_pubkey=dest, lamports=1))
    lookup = AddressLookupTableAccount(
        Pubkey.from_string("AddressLookupTab1e1111111111111111111111111"), [dest]
    )
    message = MessageV0.try_compile(payer, [instruction], [lookup], Hash.default())
    tx = VersionedTransaction.populate(message, [Signature.default()])
    with pytest.raises(TxLookupTableError):
        build_transaction(
            swap_transaction_b64=base64.b64encode(bytes(tx)).decode("ascii"),
            expected_input_mint=str(payer),
            expected_output_mint=str(dest),
        )
