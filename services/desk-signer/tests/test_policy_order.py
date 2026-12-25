"""LIV-18: policy evaluation order is deny-before-allow, pinned literally."""

from __future__ import annotations

from dataclasses import replace

from desk_signer.policy import (
    POLICY_ORDER,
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


def _valid() -> tuple[Policy, Frame]:
    policy = _policy()
    frame = Frame(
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
    return policy, replace(frame, final_bytes=policy.canonical_bytes(frame, blockhash=BLOCKHASH))


def test_policy_order_is_pinned() -> None:
    assert POLICY_ORDER == (
        "deny_alt",
        "deny_unlisted",
        "deny_token2022_non_ata",
        "deny_destination",
        "deny_foreign_blockhash",
        "deny_oversize",
        "verify_final_bytes",
        "allow",
    )


def test_first_deny_wins_over_later_denies() -> None:
    policy, frame = _valid()
    multi = replace(
        frame,
        address_table_refs=("lookup-1",),
        desk_blockhash="STALE",
        final_bytes=b"tampered",
        instructions=(Instruction(program="evil", name="drain", amount_lamports=10**12),),
    )
    decision = policy.evaluate(multi)
    assert decision.allowed is False
    assert decision.step == "deny_alt"


def test_unlisted_beats_later_denies() -> None:
    policy, frame = _valid()
    bad = replace(
        frame,
        desk_blockhash="STALE",
        final_bytes=b"tampered",
        instructions=(Instruction(program="evil", name="drain"),),
    )
    decision = policy.evaluate(bad)
    assert decision.allowed is False
    assert decision.step == "deny_unlisted"


def test_foreign_blockhash_beats_byte_verification() -> None:
    policy, frame = _valid()
    bad = replace(frame, desk_blockhash="STALE", final_bytes=b"tampered")
    decision = policy.evaluate(bad)
    assert decision.allowed is False
    assert decision.step == "deny_foreign_blockhash"


def test_byte_verification_beats_allow() -> None:
    policy, frame = _valid()
    bad = replace(frame, final_bytes=b"tampered")
    decision = policy.evaluate(bad)
    assert decision.allowed is False
    assert decision.step == "verify_final_bytes"


def test_allow_is_last_and_approves() -> None:
    policy, frame = _valid()
    decision = policy.evaluate(frame)
    assert decision.allowed is True
    assert decision.step == POLICY_ORDER[-1] == "allow"
