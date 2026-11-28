"""Desk-side signer client (LIV-09 desk side, criterion 12 desk side).

Implements the 18-01 single-send contract over the IPC channel to the 18-04
signer service:

- the SIGNED row is persisted and fsynced *before* the send frame leaves
  the desk (``SEND_ORDER`` order);
- at most one send attempt per frame (``MAX_SEND_RETRIES`` is 0);
- an UNKNOWN outcome is returned, never retried (``may_retry`` is False).

Desk-side allowlist prechecks mirror the 18-04 policy order but never
substitute for it: the signer stays authoritative. Non-conformant frames
are refused before any IPC, and the refusal names the violated rule.

Hard rules: stdlib plus existing core types only. No chain SDK import, no
send path outside the single IPC frame, no key storage, no socket
ownership beyond the injected caller handle the 18-04 IPC defines.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from pumpgrok.core.errors import PumpgrokError
from pumpgrok.core.signer_protocol import (
    MAX_SEND_RETRIES,
    SEND_ORDER,
    SendOutcome,
    SendRequest,
    SendResult,
    may_retry,
)

__all__ = [
    "AllowlistedInstruction",
    "DEFAULT_ALLOWLIST",
    "FinalBytesMismatchError",
    "FsyncFileSink",
    "Instruction",
    "IpcResponse",
    "IpcTransport",
    "PolicyRefusalError",
    "SignedRowMismatchError",
    "SignedRowSink",
    "SignerClient",
    "SignerFrame",
    "Token2022Destination",
]

#: Desk-side allowlist, mirroring the 18-04 policy order. (program, instruction).
DEFAULT_ALLOWLIST: frozenset[tuple[str, str]] = frozenset(
    {
        ("system", "transfer"),
        ("spl-token", "transfer"),
        ("spl-token-2022", "transfer"),
        ("associated-token", "create"),
        ("compute-budget", "set-compute-unit-limit"),
        ("compute-budget", "set-compute-unit-price"),
        ("memo", "memo"),
    }
)

#: Violation rule names, in 18-04 policy evaluation order (deny before allow).
AllowlistedInstruction = tuple[str, str]

_RULE_ALLOWLIST = "allowlist"
_RULE_ALT_REFUSED = "alt-refused"
_RULE_TOKEN2022 = "token2022-wallet-ata"
_RULE_BLOCKHASH = "signer-owned-blockhash"
_RULE_FINAL_BYTES = "final-bytes"

_BLOCKHASH_SOURCE_SIGNER = "signer"


class PolicyRefusalError(PumpgrokError):
    """A frame was refused before IPC. ``rule`` names the violated policy rule."""

    code = "signer_policy_refusal"


class FinalBytesMismatchError(PolicyRefusalError):
    """The signed return differs from the policy-approved bytes."""

    code = "signer_final_bytes_mismatch"


class SignedRowMismatchError(PumpgrokError):
    """The request row id and the frame row id disagree (fail-closed)."""

    code = "signed_row_mismatch"


@dataclass(frozen=True)
class Instruction:
    """One instruction the frame asks the signer to approve."""

    program: str
    name: str


@dataclass(frozen=True)
class Token2022Destination:
    """One Token-2022 transfer destination: wallet plus its ATA."""

    wallet: str
    ata: str


@dataclass(frozen=True)
class SignerFrame:
    """One desk-side send frame, prechecked before IPC."""

    signed_row_id: str
    instructions: tuple[Instruction, ...]
    transaction_b64: str = ""
    address_lookup_tables: tuple[str, ...] = ()
    token2022_destinations: tuple[Token2022Destination, ...] = ()
    blockhash_slot: str = ""
    blockhash_source: str = ""


@dataclass(frozen=True)
class IpcResponse:
    """The signer service reply to one frame: exactly one attempt."""

    outcome: SendOutcome
    signed_bytes: str = ""
    ref: str = ""


class IpcTransport(Protocol):
    """Caller handle for the 18-04 IPC channel. Implemented by the IPC owner."""

    def send_frame(self, frame: SignerFrame) -> IpcResponse:
        """Deliver one frame to the signer; called at most once per frame."""
        ...


class SignedRowSink(Protocol):
    """Durable SIGNED-row store. Returns only after the row is fsynced."""

    def persist_signed(self, row_id: str, payload: Mapping[str, Any]) -> None:
        """Persist and fsync the SIGNED row named by ``row_id``."""
        ...


class FsyncFileSink:
    """File-backed SIGNED-row sink: JSON write plus ``os.fsync``."""

    def __init__(self, directory: str | Path) -> None:
        if directory is None or str(directory) == "":
            raise SignedRowMismatchError("signed-row directory must be non-empty")
        self._directory = Path(directory)
        self._directory.mkdir(parents=True, exist_ok=True)

    def persist_signed(self, row_id: str, payload: Mapping[str, Any]) -> None:
        """Write ``<row_id>.json`` and fsync before returning."""
        if not row_id:
            raise SignedRowMismatchError("signed-row id must be non-empty")
        import json

        target = self._directory / f"{row_id}.json"
        body = json.dumps(dict(payload), sort_keys=True).encode("utf-8")
        with open(target, "wb") as handle:
            handle.write(body)
            handle.flush()
            os.fsync(handle.fileno())


@dataclass
class SignerClient:
    """Desk-side client implementing the single-send contract over IPC."""

    transport: IpcTransport
    sink: SignedRowSink
    allowlist: frozenset[tuple[str, str]] = field(default_factory=lambda: DEFAULT_ALLOWLIST)

    def __post_init__(self) -> None:
        if self.transport is None:
            raise SignedRowMismatchError("IPC transport handle is required")
        if self.sink is None:
            raise SignedRowMismatchError("SIGNED-row sink is required")
        if self.allowlist is None:
            raise SignedRowMismatchError("allowlist must not be None")

    @property
    def max_retries(self) -> int:
        """Always 0 (``MAX_SEND_RETRIES``): the desk never resubmits."""
        return MAX_SEND_RETRIES

    def submit(self, request: SendRequest, frame: SignerFrame) -> SendResult:
        """Persist+fsync the SIGNED row, then emit exactly one send frame.

        Order is ``SEND_ORDER``: ``signed_row_fsync`` (index 0) before
        ``send`` (index 1). Any outcome, including UNKNOWN, is returned and
        never retried.
        """
        if not request.signed_row_id:
            raise SignedRowMismatchError("request must name a SIGNED row")
        if frame.signed_row_id != request.signed_row_id:
            raise SignedRowMismatchError(
                "request row and frame row disagree",
                request_row=request.signed_row_id,
                frame_row=frame.signed_row_id,
            )
        self._precheck(frame)
        self.sink.persist_signed(
            frame.signed_row_id,
            {
                "signed_row_id": frame.signed_row_id,
                "transaction_b64": frame.transaction_b64,
            },
        )
        response = self.transport.send_frame(frame)
        self._verify_final_bytes(frame, response)
        outcome = response.outcome
        if may_retry(outcome, 1):
            raise SignedRowMismatchError("retry is never allowed; single send only")
        return SendResult(outcome=outcome, attempts=1, ref=response.ref)

    def _precheck(self, frame: SignerFrame) -> None:
        """Desk-side prechecks in 18-04 policy order; refuse before IPC."""
        for instruction in frame.instructions:
            if (instruction.program, instruction.name) not in self.allowlist:
                raise PolicyRefusalError(
                    f"instruction {instruction.program}::{instruction.name}"
                    f" is not allowlisted (rule {_RULE_ALLOWLIST})",
                    rule=_RULE_ALLOWLIST,
                )
        if frame.address_lookup_tables:
            raise PolicyRefusalError(
                f"address lookup tables are refused (rule {_RULE_ALT_REFUSED})",
                rule=_RULE_ALT_REFUSED,
            )
        for destination in frame.token2022_destinations:
            if not destination.wallet or not destination.ata:
                raise PolicyRefusalError(
                    "Token-2022 destination needs a wallet and its ATA"
                    f" (rule {_RULE_TOKEN2022})",
                    rule=_RULE_TOKEN2022,
                )
        if not frame.blockhash_slot or frame.blockhash_source != _BLOCKHASH_SOURCE_SIGNER:
            raise PolicyRefusalError(
                "blockhash must be signer-owned (rule "
                f"{_RULE_BLOCKHASH})",
                rule=_RULE_BLOCKHASH,
            )
        if not frame.transaction_b64:
            raise PolicyRefusalError(
                f"final bytes are missing (rule {_RULE_FINAL_BYTES})",
                rule=_RULE_FINAL_BYTES,
            )

    @staticmethod
    def _verify_final_bytes(frame: SignerFrame, response: IpcResponse) -> None:
        """The signed return must equal the policy-approved bytes."""
        if response.signed_bytes != frame.transaction_b64:
            raise FinalBytesMismatchError(
                "signed return differs from approved bytes"
                f" (rule {_RULE_FINAL_BYTES})",
                rule=_RULE_FINAL_BYTES,
            )


assert SEND_ORDER == ("signed_row_fsync", "send")
