"""Transaction builder for Jupiter swap responses (Slice 1, LIV/WP1).

Takes the base64 ``swapTransaction`` string from Jupiter's swap/order flow,
decodes it as a Solana versioned (v0) or legacy transaction, verifies it is
unsigned, checks the expected input/output mints and (optionally) the input
amount against the transaction's own accounts and top-level transfers, and
produces the instruction description tuple the desk-signer policy consumes
(the ``program`` / ``name`` / ``source`` / ``destination`` /
``amount_lamports`` keys projected by
``pumpgrok.execution.live.signer_client``).

Decoding uses the venue SDK (``solders``) under the owner-approved INV-S-01
amendment of 2026-11-29 (``.planning/AMENDMENT-2026-11-29.md``): this module
is the one place under ``src/pumpgrok`` where that import is allowed, and
only for transaction decoding and unsigned-transaction inspection. The
module names no signing or key-material symbol, holds no keys, and every
signing-symbol rule of INV-S-01 keeps applying to it in full;
``tests/safety/test_signer_isolation.py`` pins both halves of that bargain.

Fail closed: malformed bytes, a signed transaction, a mint or amount
mismatch, an address-lookup-table transaction (the signer policy refuses
ALT frames outright, ``deny_alt``), or trailing garbage all raise a typed
``TxBuilderError`` subclass. Nothing here connects, signs, or sends.
"""

from __future__ import annotations

import base64
import binascii
import struct
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from solders.message import MessageV0
from solders.transaction import VersionedTransaction

from pumpgrok.core.errors import PumpgrokError

#: Canonical wrapped-SOL mint (the desk's SOL leg for mint checks).
SOL_MINT = "So11111111111111111111111111111111111111112"

SYSTEM_PROGRAM_ID = "11111111111111111111111111111111"
TOKEN_PROGRAM_ID = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105 - program id  # pragma: allowlist secret: public SPL Token program id, not a credential
TOKEN_2022_PROGRAM_ID = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105 - program id  # pragma: allowlist secret: public SPL Token-2022 program id, not a credential

#: Signer-policy program labels for the programs this builder can name.
_PROGRAM_LABELS = {
    SYSTEM_PROGRAM_ID: "system",
    TOKEN_PROGRAM_ID: "spl-token",
    TOKEN_2022_PROGRAM_ID: "spl-token-2022",
}

_ZERO_SIGNATURE = bytes(64)


class TxBuilderError(PumpgrokError):
    """Base for builder refusals; the transaction was not described."""

    code = "tx_builder"


class TxMalformedError(TxBuilderError):
    """The bytes are not a well-formed Solana transaction."""

    code = "tx_malformed"


class TxAlreadySignedError(TxBuilderError):
    """A signature slot is non-zero; the desk only describes unsigned transactions."""

    code = "tx_already_signed"


class TxMintMismatchError(TxBuilderError):
    """An expected mint is not referenced by the transaction."""

    code = "tx_mint_mismatch"


class TxAmountMismatchError(TxBuilderError):
    """No top-level transfer carries the expected input amount."""

    code = "tx_amount_mismatch"


class TxLookupTableError(TxBuilderError):
    """Address lookup tables are refused (signer policy ``deny_alt``)."""

    code = "tx_lookup_table"


class _InstructionLike(Protocol):
    """The decoded-instruction shape this builder reads (solders' compiled form)."""

    @property
    def program_id_index(self) -> int:
        """Index of the instruction's program in the message account keys."""

    @property
    def accounts(self) -> Sequence[int]:
        """Indices of the instruction's accounts in the message account keys."""

    @property
    def data(self) -> bytes:
        """The instruction's opaque data payload."""


@dataclass(frozen=True)
class _CompiledInstruction:
    program_id: str
    accounts: tuple[str, ...]
    data: bytes


@dataclass(frozen=True)
class BuiltTransaction:
    """A validated unsigned transaction plus its signer instruction descriptions."""

    transaction_b64: str
    raw: bytes
    version: int | None  # 0 for a v0 message, None for a legacy message
    fee_payer: str
    recent_blockhash: str
    account_keys: tuple[str, ...]
    instructions: tuple[dict[str, Any], ...]


def _describe(instruction: _CompiledInstruction, transfer_mints: list[str]) -> dict[str, Any]:
    """Project one compiled instruction onto the signer description keys."""
    program = _PROGRAM_LABELS.get(instruction.program_id, instruction.program_id)
    accounts = instruction.accounts
    source = accounts[0] if accounts else ""
    destination = accounts[1] if len(accounts) > 1 else ""
    name = "instruction"
    amount = 0
    data = instruction.data
    if instruction.program_id == SYSTEM_PROGRAM_ID:
        if len(data) >= 12 and struct.unpack_from("<I", data, 0)[0] == 2 and len(accounts) >= 2:
            name = "transfer"
            amount = struct.unpack_from("<Q", data, 4)[0]
            source, destination = accounts[0], accounts[1]
    elif instruction.program_id in (TOKEN_PROGRAM_ID, TOKEN_2022_PROGRAM_ID):
        if len(data) >= 9 and data[0] == 3 and len(accounts) >= 2:
            name = "transfer"
            amount = struct.unpack_from("<Q", data, 1)[0]
            source, destination = accounts[0], accounts[1]
        elif len(data) >= 10 and data[0] == 12 and len(accounts) >= 3:
            name = "transfer"
            amount = struct.unpack_from("<Q", data, 1)[0]
            source, destination = accounts[0], accounts[2]
            transfer_mints.append(accounts[1])
    return {
        "program": program,
        "name": name,
        "source": source,
        "destination": destination,
        "amount_lamports": amount,
    }


def _decode(raw: bytes) -> VersionedTransaction:
    """Decode the wire bytes as a versioned or legacy transaction; fail closed.

    The decode must round-trip byte-for-byte: anything the decoder drops or
    rewrites (trailing garbage included) makes the bytes malformed here.
    """
    try:
        transaction = VersionedTransaction.from_bytes(raw)
    except Exception as exc:
        raise TxMalformedError(f"transaction bytes do not decode: {exc}") from exc
    if bytes(transaction) != raw:
        raise TxMalformedError("trailing bytes after the transaction body")
    return transaction


def _check_unsigned(transaction: VersionedTransaction) -> None:
    """Refuse any non-zero signature slot; the desk describes unsigned transactions."""
    slots = transaction.signatures
    if len(slots) != transaction.message.header.num_required_signatures:
        raise TxMalformedError("signature count does not match the message header")
    if any(bytes(slot) != _ZERO_SIGNATURE for slot in slots):
        raise TxAlreadySignedError("transaction carries a non-zero signature; refusing")


def _compile(
    items: Sequence[_InstructionLike], keys: tuple[str, ...]
) -> tuple[_CompiledInstruction, ...]:
    """Resolve decoded instructions against the message's static keys."""
    compiled: list[_CompiledInstruction] = []
    for item in items:
        if item.program_id_index >= len(keys) or any(index >= len(keys) for index in item.accounts):
            raise TxMalformedError("instruction index is out of range")
        compiled.append(
            _CompiledInstruction(
                program_id=keys[item.program_id_index],
                accounts=tuple(keys[index] for index in item.accounts),
                data=bytes(item.data),
            )
        )
    return tuple(compiled)


def _check_expectations(
    descriptions: tuple[dict[str, Any], ...],
    referenced: set[str],
    *,
    expected_input_mint: str,
    expected_output_mint: str,
    expected_amount_lamports: int | None,
) -> None:
    """Refuse when an expected mint or the expected amount is absent."""
    for label, mint in (
        ("input", expected_input_mint),
        ("output", expected_output_mint),
    ):
        if mint not in referenced:
            raise TxMintMismatchError(f"expected {label} mint {mint} is not in the transaction")
    if expected_amount_lamports is not None and all(
        item["amount_lamports"] != expected_amount_lamports for item in descriptions
    ):
        raise TxAmountMismatchError(
            f"no top-level transfer carries the expected amount {expected_amount_lamports}"
        )


def build_transaction(
    *,
    swap_transaction_b64: str,
    expected_input_mint: str,
    expected_output_mint: str,
    expected_amount_lamports: int | None = None,
) -> BuiltTransaction:
    """Decode and validate one Jupiter swap transaction; fail closed on any doubt.

    ``expected_input_mint`` / ``expected_output_mint`` must each be referenced
    by the transaction (as an account key or a transfer-checked mint), and
    ``expected_amount_lamports``, when given, must equal the amount of at
    least one described top-level transfer.
    """
    if not expected_input_mint or not expected_output_mint:
        raise TxMintMismatchError("expected input and output mints must be non-empty")
    if expected_amount_lamports is not None and expected_amount_lamports <= 0:
        raise TxAmountMismatchError("expected amount must be positive when given")
    try:
        raw = base64.b64decode(swap_transaction_b64.encode("ascii"), validate=True)
    except (binascii.Error, ValueError, UnicodeEncodeError) as exc:
        raise TxMalformedError(f"swap transaction is not valid base64: {exc}") from exc
    if not raw:
        raise TxMalformedError("swap transaction carries no bytes")
    transaction = _decode(raw)
    _check_unsigned(transaction)
    message = transaction.message
    if isinstance(message, MessageV0):
        version: int | None = 0
        if message.address_table_lookups:
            # Checked before account indices: lookup-referenced indices point
            # past the static keys by design, and ALT frames are refused anyway.
            raise TxLookupTableError("address lookup tables are refused (signer deny_alt)")
    else:
        version = None
    keys = tuple(str(key) for key in message.account_keys)
    if not keys:
        raise TxMalformedError("transaction names no account keys")
    compiled = _compile(message.instructions, keys)
    transfer_mints: list[str] = []
    descriptions = tuple(_describe(item, transfer_mints) for item in compiled)
    _check_expectations(
        descriptions,
        set(keys) | set(transfer_mints),
        expected_input_mint=expected_input_mint,
        expected_output_mint=expected_output_mint,
        expected_amount_lamports=expected_amount_lamports,
    )
    return BuiltTransaction(
        transaction_b64=swap_transaction_b64,
        raw=raw,
        version=version,
        fee_payer=keys[0],
        recent_blockhash=str(message.recent_blockhash),
        account_keys=keys,
        instructions=descriptions,
    )
