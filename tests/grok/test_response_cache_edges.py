"""GRK-02 edges: key-field refusals, TTL expiry, LRU eviction and fail-closed storage errors.

The sidecar cache must refuse any input that could make two different requests share a
key, expire rows by the injected clock, evict the least recently used row past its cap, and
surface every storage failure as CacheUnavailable rather than a silent miss.
"""

from __future__ import annotations

import sqlite3
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from pumpgrok.grok.cache import (
    NEGATIVE_TTL_S,
    TTL_S_BY_AGENT,
    CachedResult,
    CacheUnavailable,
    ResponseCache,
    build_cache_key_payload,
    scalar_fields,
)
from pumpgrok.replay.clock import FixtureClock

START = 1_800_000_000.0


# --------------------------------------------------------------------------- key payloads


@pytest.mark.parametrize("bad", [True, 1.5, None, b"bytes"])
def test_key_payload_refuses_non_int_str_fields(bad: Any) -> None:
    with pytest.raises(TypeError, match="agent"):
        build_cache_key_payload(agent=bad, model="m", prompt_hash="p", consequence_id="c")


def test_scalar_fields_keeps_ints_strings_and_finite_decimals() -> None:
    assert scalar_fields({"count": 3, "label": "x", "ratio": Decimal("1.50")}) == {
        "count": 3,
        "label": "x",
        "ratio": "1.50",
    }


@pytest.mark.parametrize(
    ("fields", "error", "match"),
    [
        ({"": 1}, TypeError, "non-empty strings"),
        ({7: 1}, TypeError, "non-empty strings"),
        ({"created_at": 1}, ValueError, "stripped from the key"),
        ({"seed": 1}, ValueError, "stripped from the key"),
        ({"ratio": Decimal("NaN")}, ValueError, "non-finite"),
        ({"ratio": Decimal("Infinity")}, ValueError, "non-finite"),
        ({"flag": True}, TypeError, "got bool"),
        ({"price": 1.5}, TypeError, "got float"),
        ({"items": [1]}, TypeError, "got list"),
    ],
)
def test_scalar_fields_refuses_unsafe_inputs(
    fields: dict[Any, object], error: type[Exception], match: str
) -> None:
    with pytest.raises(error, match=match):
        scalar_fields(fields)


# --------------------------------------------------------------------------- ResponseCache


def _cache(tmp_path: Path, *, max_rows: int = 10) -> tuple[ResponseCache, FixtureClock]:
    clock = FixtureClock(START)
    return ResponseCache(tmp_path / "cache.sqlite", clock, max_rows=max_rows), clock


def test_ok_entry_lives_for_the_agent_ttl_then_expires_and_is_deleted(tmp_path: Path) -> None:
    cache, clock = _cache(tmp_path)
    cache.put_ok("k", agent="checker", response='{"ok":1}')
    clock.advance_to(START + TTL_S_BY_AGENT["checker"] - 1)
    assert cache.get("k") == CachedResult(status="ok", response='{"ok":1}')
    clock.advance_to(START + TTL_S_BY_AGENT["checker"])
    assert cache.get("k") is None
    assert cache.count() == 0


def test_error_entry_is_negative_for_its_own_ttl(tmp_path: Path) -> None:
    cache, clock = _cache(tmp_path)
    cache.put_error("k", agent="narrative")
    assert cache.get("k") == CachedResult(status="error", response=None)
    clock.advance_to(START + NEGATIVE_TTL_S)
    assert cache.get("k") is None


def test_a_write_drops_expired_rows(tmp_path: Path) -> None:
    cache, clock = _cache(tmp_path)
    cache.put_error("old", agent="checker")
    assert cache.count() == 1
    clock.advance_to(START + NEGATIVE_TTL_S)
    cache.put_ok("new", agent="checker", response="r")
    assert cache.count() == 1
    assert cache.get("old") is None


def test_the_least_recently_used_row_is_evicted_past_the_cap(tmp_path: Path) -> None:
    cache, _ = _cache(tmp_path, max_rows=2)
    cache.put_ok("a", agent="auditor", response="A")
    cache.put_ok("b", agent="auditor", response="B")
    assert cache.get("a") is not None  # touching "a" makes "b" the oldest
    cache.put_ok("c", agent="auditor", response="C")
    assert cache.count() == 2
    assert cache.get("b") is None
    assert cache.get("a") == CachedResult(status="ok", response="A")
    assert cache.get("c") == CachedResult(status="ok", response="C")


def test_an_agent_without_a_ttl_is_refused(tmp_path: Path) -> None:
    cache, _ = _cache(tmp_path)
    with pytest.raises(ValueError, match="no cache TTL"):
        cache.put_ok("k", agent="unknown-agent", response="r")
    assert cache.count() == 0


def test_an_unopenable_store_is_unavailable(tmp_path: Path) -> None:
    # A directory cannot be opened as a database file.
    with pytest.raises(CacheUnavailable):
        ResponseCache(tmp_path, FixtureClock(START))


def _cache_over_foreign_table(tmp_path: Path) -> ResponseCache:
    """A store whose grok_cache table has another shape: every read and write fails."""
    path = tmp_path / "foreign.sqlite"
    con = sqlite3.connect(path)
    try:
        con.execute("CREATE TABLE grok_cache (key TEXT PRIMARY KEY)")
        con.commit()
    finally:
        con.close()
    return ResponseCache(path, FixtureClock(START))


def test_a_failed_read_is_unavailable_not_a_miss(tmp_path: Path) -> None:
    with pytest.raises(CacheUnavailable, match="read failed"):
        _cache_over_foreign_table(tmp_path).get("k")


def test_a_failed_write_is_unavailable_and_rolled_back(tmp_path: Path) -> None:
    cache = _cache_over_foreign_table(tmp_path)
    with pytest.raises(CacheUnavailable, match="write failed"):
        cache.put_ok("k", agent="checker", response="r")
    assert cache.count() == 0
