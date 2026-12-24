"""LIV-18: the final bytes must equal the policy-approved bytes."""

from __future__ import annotations

from dataclasses import replace

from desk_signer.policy import (
    FixedBlockhashSource,
    Frame,
    Instruction,
    Policy,
)

BLOCKHASH = "BH-9"


def _policy() -> Policy:
    return Policy(
        wallet_atas=frozenset({"ATA-1"}),
        destinations=frozenset({"DST"}),
        blockhash=FixedBlockhashSource(BLOCKHASH),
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


def test_matching_final_bytes_are_allowed() -> None:
    policy = _policy()
    frame = replace(_frame(), final_bytes=policy.canonical_bytes(_frame(), blockhash=BLOCKHASH))
    assert policy.evaluate(frame).allowed is True


def test_flipped_byte_is_refused() -> None:
    policy = _policy()
    approved = policy.canonical_bytes(_frame(), blockhash=BLOCKHASH)
    mutated = approved[:-1] + (b"\x00" if approved[-1:] != b"\x00" else b"\x01")
    frame = replace(_frame(), final_bytes=mutated)
    decision = policy.evaluate(frame)
    assert decision.allowed is False
    assert decision.step == "verify_final_bytes"


def test_mutated_amount_with_old_bytes_is_refused() -> None:
    policy = _policy()
    base = _frame()
    approved = policy.canonical_bytes(base, blockhash=BLOCKHASH)
    changed = replace(base, instructions=(replace(base.instructions[0], amount_lamports=1),))
    frame = replace(changed, final_bytes=approved)
    decision = policy.evaluate(frame)
    assert decision.allowed is False
    assert decision.step == "verify_final_bytes"


def test_empty_final_bytes_are_refused() -> None:
    policy = _policy()
    decision = policy.evaluate(_frame())
    assert decision.allowed is False
    assert decision.step == "verify_final_bytes"
