"""HOST-10: tokens shorter than 32 bytes or duplicated are refused."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "services" / "desk-gateway" / "src"))

from desk_gateway.config import MIN_TOKEN_BYTES, validate_tokens

GOOD = "x" * 32
OTHER = "y" * 32


def test_good_tokens_pass() -> None:
    validate_tokens({"a": GOOD, "b": OTHER})


def test_short_token_refused() -> None:
    try:
        validate_tokens({"a": "short"})
    except ValueError:
        return
    raise AssertionError("short token must raise")


def test_31_byte_token_refused() -> None:
    assert MIN_TOKEN_BYTES == 32
    try:
        validate_tokens({"a": "x" * (MIN_TOKEN_BYTES - 1)})
    except ValueError:
        return
    raise AssertionError("31-byte token must raise")


def test_empty_token_refused() -> None:
    try:
        validate_tokens({"a": ""})
    except ValueError:
        return
    raise AssertionError("empty token must raise")


def test_equal_tokens_refused() -> None:
    try:
        validate_tokens({"a": GOOD, "b": GOOD})
    except ValueError:
        return
    raise AssertionError("equal tokens must raise")
