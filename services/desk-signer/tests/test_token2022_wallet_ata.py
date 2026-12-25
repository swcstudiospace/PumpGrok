"""LIV-18: Token-2022 transfers land only on wallet ATAs."""

from __future__ import annotations

from dataclasses import replace

from desk_signer.policy import (
    FixedBlockhashSource,
    Frame,
    Instruction,
    Policy,
)

BLOCKHASH = "BH-9"
WALLET_ATAS = frozenset({"ATA-1", "ATA-2"})


def _policy(atas: frozenset[str] = WALLET_ATAS) -> Policy:
    return Policy(
        wallet_atas=atas,
        destinations=frozenset({"DST"}),
        blockhash=FixedBlockhashSource(BLOCKHASH),
    )


def _token2022(destination: str) -> Frame:
    return Frame(
        frame_id="f-22",
        nonce=1,
        instructions=(
            Instruction(
                program="spl-token-2022",
                name="transfer",
                source="SRC",
                destination=destination,
                amount_lamports=250,
            ),
        ),
    )


def test_wallet_ata_destination_is_allowed() -> None:
    policy = _policy()
    base = _token2022("ATA-1")
    frame = replace(base, final_bytes=policy.canonical_bytes(base, blockhash=BLOCKHASH))
    assert policy.evaluate(frame).allowed is True


def test_non_ata_destination_is_refused() -> None:
    policy = _policy()
    frame = replace(
        _token2022("RANDOM-ACCOUNT"),
        final_bytes=policy.canonical_bytes(_token2022("RANDOM-ACCOUNT"), blockhash=BLOCKHASH),
    )
    decision = policy.evaluate(frame)
    assert decision.allowed is False
    assert decision.step == "deny_token2022_non_ata"


def test_empty_ata_set_refuses_every_token2022_transfer() -> None:
    policy = _policy(frozenset())
    base = _token2022("ATA-1")
    frame = replace(base, final_bytes=policy.canonical_bytes(base, blockhash=BLOCKHASH))
    decision = policy.evaluate(frame)
    assert decision.allowed is False
    assert decision.step == "deny_token2022_non_ata"


def test_rule_is_scoped_to_token2022() -> None:
    policy = _policy()
    frame = Frame(
        frame_id="f-sys",
        nonce=2,
        instructions=(
            Instruction(
                program="system",
                name="transfer",
                source="SRC",
                destination="DST",  # listed, but not an ATA
                amount_lamports=100,
            ),
        ),
    )
    approved = replace(frame, final_bytes=policy.canonical_bytes(frame, blockhash=BLOCKHASH))
    assert policy.evaluate(approved).allowed is True
