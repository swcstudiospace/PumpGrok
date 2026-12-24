"""LIV-18: any address lookup table reference refuses the frame."""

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


def test_single_table_ref_is_refused() -> None:
    policy = _policy()
    frame = replace(
        _frame(),
        address_table_refs=("lookup-1",),
        final_bytes=policy.canonical_bytes(_frame(), blockhash=BLOCKHASH),
    )
    decision = policy.evaluate(frame)
    assert decision.allowed is False
    assert decision.step == "deny_alt"


def test_table_ref_wins_over_valid_instructions() -> None:
    policy = _policy()
    clean = replace(_frame(), final_bytes=policy.canonical_bytes(_frame(), blockhash=BLOCKHASH))
    assert policy.evaluate(clean).allowed is True
    with_ref = replace(clean, address_table_refs=("lookup-1", "lookup-2"))
    decision = policy.evaluate(with_ref)
    assert decision.allowed is False
    assert decision.step == "deny_alt"
