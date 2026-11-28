"""The arm binds exact (strategy id, parameter-set hash) pairs (LIV-17).

A listed pair verifies; an unlisted strategy or a rotated params hash for the
same strategy fails and needs a new arm. The scope list cannot be empty, and
matching is exact: no wildcards, no prefix match. All cases fail on the
current code: the module does not exist yet.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from pumpgrok.config.settings import Settings
from pumpgrok.execution.live.arm import create_arm, verify

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
HASH_A = "a" * 64
HASH_B = "b" * 64
HASH_ROTATED = "c" * 64


def _settings() -> Settings:
    return Settings(
        # Live mode keeps the wallet input; paper drops it before decode.
        mode="live",
        wallet={"allowlist": []},
        live={"notional_cap_lamports": 1_000_000_000},
    )


def _arm(scopes) -> object:
    return create_arm(settings=_settings(), now=NOW, scopes=scopes)


def test_listed_pair_verifies() -> None:
    record = _arm([("strat-a", HASH_A)])
    met, _ = verify(record, _settings(), NOW, strategy_id="strat-a", params_hash=HASH_A)
    assert met is True


def test_unlisted_strategy_fails() -> None:
    record = _arm([("strat-a", HASH_A)])
    met, reason = verify(record, _settings(), NOW, strategy_id="strat-b", params_hash=HASH_A)
    assert met is False
    assert "scope" in reason


def test_rotated_params_hash_fails_for_same_strategy() -> None:
    """A rotated param hash needs a new arm, even for the same strategy id."""
    record = _arm([("strat-a", HASH_A)])
    met, reason = verify(
        record, _settings(), NOW, strategy_id="strat-a", params_hash=HASH_ROTATED
    )
    assert met is False
    assert "scope" in reason


def test_empty_scope_list_refused_at_creation() -> None:
    with pytest.raises(ValueError):
        _arm([])


def test_blank_scope_entries_refused_at_creation() -> None:
    with pytest.raises(ValueError):
        _arm([("", HASH_A)])
    with pytest.raises(ValueError):
        _arm([("strat-a", "")])


def test_multi_strategy_record_verifies_each_pair_independently() -> None:
    record = _arm([("strat-a", HASH_A), ("strat-b", HASH_B)])
    for strategy_id, params_hash in (("strat-a", HASH_A), ("strat-b", HASH_B)):
        met, _ = verify(
            record, _settings(), NOW, strategy_id=strategy_id, params_hash=params_hash
        )
        assert met is True
    met, _ = verify(record, _settings(), NOW, strategy_id="strat-c", params_hash=HASH_A)
    assert met is False
    met, _ = verify(record, _settings(), NOW, strategy_id="strat-a", params_hash=HASH_B)
    assert met is False


def test_scope_candidate_needs_both_fields() -> None:
    record = _arm([("strat-a", HASH_A)])
    met, reason = verify(record, _settings(), NOW, strategy_id="strat-a")
    assert met is False
    assert "strategy_id and params_hash" in reason


def test_prefix_match_does_not_verify() -> None:
    record = _arm([("strat-a", HASH_A)])
    met, _ = verify(
        record, _settings(), NOW, strategy_id="strat-a", params_hash=HASH_A[:32]
    )
    assert met is False
