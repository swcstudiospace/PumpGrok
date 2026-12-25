"""LIV-18: the instruction allowlist passes listed transfers and refuses the rest."""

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


def _approved(policy: Policy, frame: Frame) -> Frame:
    return replace(frame, final_bytes=policy.canonical_bytes(frame, blockhash=BLOCKHASH))


def _transfer() -> Instruction:
    return Instruction(
        program="system", name="transfer", source="SRC", destination="DST", amount_lamports=500
    )


def test_listed_transfer_is_allowed() -> None:
    policy = _policy()
    frame = _approved(policy, Frame(frame_id="f-1", nonce=1, instructions=(_transfer(),)))
    decision = policy.evaluate(frame)
    assert decision.allowed is True
    assert decision.step == "allow"


def test_unlisted_program_is_refused() -> None:
    policy = _policy()
    evil = replace(_transfer(), program="evil-program")
    frame = _approved(policy, Frame(frame_id="f-2", nonce=2, instructions=(evil,)))
    decision = policy.evaluate(frame)
    assert decision.allowed is False
    assert decision.step == "deny_unlisted"


def test_unlisted_instruction_name_is_refused() -> None:
    policy = _policy()
    evil = replace(_transfer(), name="drain")
    frame = _approved(policy, Frame(frame_id="f-3", nonce=3, instructions=(evil,)))
    decision = policy.evaluate(frame)
    assert decision.allowed is False
    assert decision.step == "deny_unlisted"


def test_empty_frame_is_refused() -> None:
    policy = _policy()
    frame = Frame(frame_id="f-4", nonce=4, instructions=())
    decision = policy.evaluate(frame)
    assert decision.allowed is False
    assert decision.step == "deny_unlisted"


def test_bypass_frame_without_the_desk_is_refused() -> None:
    """A frame crafted straight at the policy (no desk involved) is refused."""
    policy = _policy()
    bypass = Frame(
        frame_id="bypass-1",
        nonce=11,
        instructions=(
            Instruction(
                program="evil-program",
                name="transfer",
                source="SRC",
                destination="DST",
                amount_lamports=500,
            ),
        ),
        final_bytes=b"whatever the desk approved",
    )
    decision = policy.evaluate(bypass)
    assert decision.allowed is False
    assert decision.step == "deny_unlisted"
