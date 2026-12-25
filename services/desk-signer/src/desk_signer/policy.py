"""Instruction-level transaction allowlist with signer-owned blockhash (LIV-18).

A frame passes only when every check below passes, in :data:`POLICY_ORDER`:

- ``deny_alt``: any address lookup table reference refuses the frame;
- ``deny_unlisted``: every instruction must name a listed program carrying a
  listed instruction; empty frames are refused;
- ``deny_token2022_non_ata``: Token-2022 transfers land only on wallet ATAs;
- ``deny_destination``: every transfer lands on a configured destination or a
  wallet ATA; with neither configured, every frame is refused;
- ``deny_foreign_blockhash``: the desk must leave the blockhash blank; the
  signer stamps its own recent blockhash at send time and never trusts a
  desk-supplied one;
- ``deny_oversize``: non-negative amounts totaling at most the frame ceiling;
- ``verify_final_bytes``: the final bytes must equal the canonical encoding of
  the approved instructions under the signer-owned blockhash, so any
  desk-side mutation after approval is refused;
- ``allow``: the frame is approved.

Deny rules run before allow rules, and the first failing deny decides, so a
frame violating several rules reports the earliest one.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final, Protocol

from pumpgrok.core.errors import PumpgrokError
from pumpgrok.core.units import LAMPORTS_PER_SOL

#: Listed programs and, per program, the listed instruction names.
ALLOWLIST: Final[Mapping[str, frozenset[str]]] = MappingProxyType(
    {
        "system": frozenset({"transfer"}),
        "spl-token": frozenset({"transfer"}),
        "spl-token-2022": frozenset({"transfer"}),
    }
)

#: Program id for Token-2022 transfers, which are ATA-restricted.
TOKEN_2022_PROGRAM: Final[str] = "spl-token-2022"  # noqa: S105 - program id, not a credential

#: Evaluation order. Deny rules run before the allow rule; the first failing
#: deny decides. Pinned literally by ``test_policy_order.py``.
POLICY_ORDER: Final[tuple[str, ...]] = (
    "deny_alt",
    "deny_unlisted",
    "deny_token2022_non_ata",
    "deny_destination",
    "deny_foreign_blockhash",
    "deny_oversize",
    "verify_final_bytes",
    "allow",
)

#: Default per-frame value ceiling: 1 SOL, expressed in lamports.
MAX_FRAME_LAMPORTS: Final[int] = LAMPORTS_PER_SOL

#: Default cumulative ceiling over all frames signed in one UTC day: 5 SOL.
#: The server enforces it from the durable store, so a restart keeps the total.
MAX_DAILY_LAMPORTS: Final[int] = 5 * LAMPORTS_PER_SOL

#: Environment variable carrying the signer-owned recent blockhash.
BLOCKHASH_ENV: Final[str] = "DESK_SIGNER_BLOCKHASH"


class FrameRejected(PumpgrokError):
    """A frame was malformed and could not be evaluated; refused."""

    code = "frame_rejected"


@dataclass(frozen=True)
class Instruction:
    """One allowlisted instruction candidate inside a frame."""

    program: str
    name: str
    source: str = ""
    destination: str = ""
    amount_lamports: int = 0


@dataclass(frozen=True)
class Frame:
    """One send candidate: instructions plus the bytes presented for send."""

    frame_id: str
    nonce: int
    instructions: tuple[Instruction, ...] = ()
    address_table_refs: tuple[str, ...] = ()
    desk_blockhash: str = ""
    final_bytes: bytes = b""

    def to_mapping(self) -> dict[str, Any]:
        """JSON-safe form carried over the socket."""
        return {
            "frame_id": self.frame_id,
            "nonce": self.nonce,
            "instructions": [
                {
                    "program": item.program,
                    "name": item.name,
                    "source": item.source,
                    "destination": item.destination,
                    "amount_lamports": item.amount_lamports,
                }
                for item in self.instructions
            ],
            "address_table_refs": list(self.address_table_refs),
            "desk_blockhash": self.desk_blockhash,
            "final_bytes_b64": base64.b64encode(self.final_bytes).decode("ascii"),
        }

    @staticmethod
    def from_mapping(raw: Mapping[str, Any]) -> Frame:
        """Parse and validate one frame mapping; fail closed on shape."""
        try:
            frame_id = raw["frame_id"]
            nonce = raw["nonce"]
            instructions = raw.get("instructions", ())
            refs = raw.get("address_table_refs", ())
            desk_blockhash = raw.get("desk_blockhash", "")
            final_b64 = raw.get("final_bytes_b64", "")
        except (AttributeError, TypeError) as exc:
            raise FrameRejected(f"frame is not a mapping: {exc}") from exc
        if not isinstance(frame_id, str) or not frame_id:
            raise FrameRejected("frame_id must be a non-empty string")
        if not isinstance(nonce, int) or isinstance(nonce, bool):
            raise FrameRejected("nonce must be an integer")
        if not isinstance(desk_blockhash, str):
            raise FrameRejected("desk_blockhash must be a string")
        if not isinstance(final_b64, str):
            raise FrameRejected("final_bytes_b64 must be a string")
        try:
            final_bytes = base64.b64decode(final_b64.encode("ascii")) if final_b64 else b""
        except (binascii.Error, ValueError) as exc:
            raise FrameRejected(f"final_bytes_b64 is not valid base64: {exc}") from exc
        return Frame(
            frame_id=frame_id,
            nonce=nonce,
            instructions=tuple(_parse_instruction(item) for item in _as_list(instructions)),
            address_table_refs=tuple(_as_str_list(refs)),
            desk_blockhash=desk_blockhash,
            final_bytes=final_bytes,
        )


def _as_list(value: Any) -> list[Any]:
    if not isinstance(value, list):
        raise FrameRejected("instructions must be a list")
    return value


def _as_str_list(value: Any) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise FrameRejected("address_table_refs must be a list of strings")
    return list(value)


def _parse_instruction(raw: Any) -> Instruction:
    if not isinstance(raw, Mapping):
        raise FrameRejected("instruction must be a mapping")
    try:
        program = raw["program"]
        name = raw["name"]
    except KeyError as exc:
        raise FrameRejected(f"instruction is missing {exc}") from exc
    source = raw.get("source", "")
    destination = raw.get("destination", "")
    amount = raw.get("amount_lamports", 0)
    if not isinstance(program, str) or not isinstance(name, str):
        raise FrameRejected("instruction program and name must be strings")
    if not isinstance(source, str) or not isinstance(destination, str):
        raise FrameRejected("instruction source and destination must be strings")
    if not isinstance(amount, int) or isinstance(amount, bool):
        raise FrameRejected("instruction amount_lamports must be an integer")
    return Instruction(
        program=program, name=name, source=source, destination=destination, amount_lamports=amount
    )


@dataclass(frozen=True)
class Decision:
    """One policy verdict: whether the frame is approved and which step decided."""

    allowed: bool
    step: str
    reason: str
    approved: bytes = b""


class BlockhashSource(Protocol):
    """Where the signer-owned recent blockhash comes from."""

    def current(self) -> str:
        """Return the signer-owned recent blockhash (never desk-supplied)."""
        ...


class FixedBlockhashSource:
    """One pinned blockhash (tests and single-value operators)."""

    def __init__(self, blockhash: str) -> None:
        if not blockhash:
            raise ValueError("blockhash must be non-empty")
        self._blockhash = blockhash

    def current(self) -> str:
        """Return the pinned blockhash."""
        return self._blockhash


class EnvBlockhashSource:
    """Blockhash from the signer process environment (never the desk channel)."""

    def __init__(self, environ: Mapping[str, str] | None = None) -> None:
        source = os.environ if environ is None else environ
        blockhash = (source.get(BLOCKHASH_ENV) or "").strip()
        if not blockhash:
            raise FrameRejected(f"{BLOCKHASH_ENV} is not set")
        self._blockhash = blockhash

    def current(self) -> str:
        """Return the environment-provided blockhash."""
        return self._blockhash


def canonical_allowlist() -> bytes:
    """Stable encoding of the allowlist; attestation digests this."""
    entries = [(program, sorted(names)) for program, names in ALLOWLIST.items()]
    return json.dumps(sorted(entries), separators=(",", ":")).encode()


def allowlist_digest() -> str:
    """SHA-256 hex of the canonical allowlist (the attested policy identity)."""
    return hashlib.sha256(canonical_allowlist()).hexdigest()


class Policy:
    """The instruction allowlist plus signer-owned blockhash and byte checks."""

    def __init__(
        self,
        *,
        wallet_atas: frozenset[str],
        blockhash: BlockhashSource,
        max_frame_lamports: int = MAX_FRAME_LAMPORTS,
        destinations: frozenset[str] = frozenset(),
        max_daily_lamports: int = MAX_DAILY_LAMPORTS,
    ) -> None:
        if max_frame_lamports <= 0:
            raise ValueError(f"max_frame_lamports must be positive, got {max_frame_lamports}")
        if max_daily_lamports <= 0:
            raise ValueError(f"max_daily_lamports must be positive, got {max_daily_lamports}")
        self._wallet_atas = wallet_atas
        self._destinations = destinations | wallet_atas
        self.max_daily_lamports = max_daily_lamports
        self._blockhash = blockhash
        self._max_frame_lamports = max_frame_lamports

    @property
    def wallet_atas(self) -> frozenset[str]:
        """Wallet ATA set Token-2022 destinations must land on."""
        return self._wallet_atas

    def canonical_bytes(self, frame: Frame, *, blockhash: str) -> bytes:
        """Policy-approved bytes: canonical encoding under one blockhash."""
        payload = {
            "blockhash": blockhash,
            "frame_id": frame.frame_id,
            "instructions": [
                {
                    "amount_lamports": item.amount_lamports,
                    "destination": item.destination,
                    "name": item.name,
                    "program": item.program,
                    "source": item.source,
                }
                for item in frame.instructions
            ],
            "nonce": frame.nonce,
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()

    def evaluate(self, frame: Frame) -> Decision:
        """Run the deny rules in order, then verify bytes, then allow."""
        for refused in (
            self._deny_alt(frame),
            self._deny_unlisted(frame),
            self._deny_non_ata(frame),
            self._deny_destination(frame),
            self._deny_supplied_blockhash(frame),
            self._deny_oversize(frame),
        ):
            if refused is not None:
                return refused
        return self._verify_or_allow(frame)

    def _deny_alt(self, frame: Frame) -> Decision | None:
        """Refuse any address lookup table reference."""
        if frame.address_table_refs:
            return Decision(
                allowed=False,
                step="deny_alt",
                reason="address lookup table references are refused",
            )
        return None

    def _deny_unlisted(self, frame: Frame) -> Decision | None:
        """Refuse unlisted programs, unlisted instructions, and empty frames."""
        for item in frame.instructions:
            listed = ALLOWLIST.get(item.program)
            if listed is None or item.name not in listed:
                return Decision(
                    allowed=False,
                    step="deny_unlisted",
                    reason=f"unlisted instruction {item.program}/{item.name}",
                )
        if not frame.instructions:
            return Decision(
                allowed=False, step="deny_unlisted", reason="frame carries no instructions"
            )
        return None

    def _deny_non_ata(self, frame: Frame) -> Decision | None:
        """Refuse Token-2022 transfers landing outside wallet ATAs."""
        for item in frame.instructions:
            if item.program == TOKEN_2022_PROGRAM and item.destination not in self._wallet_atas:
                return Decision(
                    allowed=False,
                    step="deny_token2022_non_ata",
                    reason=f"Token-2022 destination {item.destination!r} is not a wallet ATA",
                )
        return None

    def _deny_destination(self, frame: Frame) -> Decision | None:
        """Refuse transfers to a destination the operator did not list."""
        for item in frame.instructions:
            if item.destination not in self._destinations:
                return Decision(
                    allowed=False,
                    step="deny_destination",
                    reason=f"destination {item.destination!r} is not on the allowlist",
                )
        return None

    def _deny_supplied_blockhash(self, frame: Frame) -> Decision | None:
        """Refuse desk-supplied blockhashes; the signer stamps its own."""
        if frame.desk_blockhash:
            return Decision(
                allowed=False,
                step="deny_foreign_blockhash",
                reason="desk-supplied blockhash is refused; the signer stamps its own",
            )
        return None

    def _deny_oversize(self, frame: Frame) -> Decision | None:
        """Refuse negative amounts and totals past the frame ceiling."""
        total = 0
        for item in frame.instructions:
            if item.amount_lamports < 0:
                return Decision(
                    allowed=False,
                    step="deny_oversize",
                    reason="negative instruction amount is refused",
                )
            total += item.amount_lamports
        if total > self._max_frame_lamports:
            return Decision(
                allowed=False,
                step="deny_oversize",
                reason=f"frame total {total} lamports exceeds ceiling {self._max_frame_lamports}",
            )
        return None

    def _verify_or_allow(self, frame: Frame) -> Decision:
        """Verify the final bytes equal the policy-approved bytes, then allow."""
        blockhash = self._blockhash.current()
        approved = self.canonical_bytes(frame, blockhash=blockhash)
        if frame.final_bytes != approved:
            return Decision(
                allowed=False,
                step="verify_final_bytes",
                reason="final bytes do not equal the policy-approved bytes",
            )
        return Decision(
            allowed=True, step="allow", reason="frame is allowlisted", approved=approved
        )
