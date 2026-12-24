"""LIV-18: the signer stamps its own blockhash; desk-supplied ones are refused."""

from __future__ import annotations

from dataclasses import replace

from desk_signer.policy import (
    FixedBlockhashSource,
    Frame,
    Instruction,
    Policy,
)

SIGNER_BLOCKHASH = "BH-9"


def _policy(blockhash: str = SIGNER_BLOCKHASH) -> Policy:
    return Policy(
        wallet_atas=frozenset({"ATA-1"}),
        destinations=frozenset({"DST"}),
        blockhash=FixedBlockhashSource(blockhash),
    )


def _frame() -> Frame:
    return Frame(
        frame_id="f-1",
        nonce=1,
        instructions=(
            Instruction(
                program="system",
                name="transfer",
                source="SRC",
                destination="DST",
                amount_lamports=500,
            ),
        ),
    )


def test_blank_blockhash_uses_the_signer_value() -> None:
    policy = _policy()
    base = _frame()
    frame = replace(base, final_bytes=policy.canonical_bytes(base, blockhash=SIGNER_BLOCKHASH))
    decision = policy.evaluate(frame)
    assert decision.allowed is True
    assert decision.step == "allow"


def test_desk_supplied_blockhash_is_refused() -> None:
    policy = _policy()
    frame = replace(
        _frame(),
        desk_blockhash="STALE",
        final_bytes=policy.canonical_bytes(_frame(), blockhash=SIGNER_BLOCKHASH),
    )
    decision = policy.evaluate(frame)
    assert decision.allowed is False
    assert decision.step == "deny_foreign_blockhash"


def test_stale_final_bytes_fail_after_rotation() -> None:
    """The send uses the signer-owned value: bytes approved under the old one fail."""
    policy = _policy()
    stale = replace(
        _frame(), final_bytes=policy.canonical_bytes(_frame(), blockhash=SIGNER_BLOCKHASH)
    )
    rotated = _policy(blockhash="BH-10")
    decision = rotated.evaluate(stale)
    assert decision.allowed is False
    assert decision.step == "verify_final_bytes"
    fresh = replace(_frame(), final_bytes=rotated.canonical_bytes(_frame(), blockhash="BH-10"))
    assert rotated.evaluate(fresh).allowed is True
