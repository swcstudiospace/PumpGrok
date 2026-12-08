"""Pipeline metadata evidence: the PumpPortal-shaped tick (metadata_uri, no image_uri).

The desk's own live stream (PumpPortal ``subscribeNewToken``) delivers a
token's name and the URI of its metadata document; it never delivers an
image URL (verified against 46,020 recorded portal frames: zero carry an
``image``/``image_uri`` key). A tick recorded from that stream therefore
carries ``metadata_uri`` where a vendor-shaped fixture tick carries
``image_uri``. These tests pin that the candidate filter credits exactly
that evidence — and nothing more: a name with no pointer at all, or a
pointer with no name, still fails closed with ``no_metadata``.
"""

from __future__ import annotations

from pumpgrok.config.settings import FilterSettings
from pumpgrok.engine.monitor import passes_filter
from pumpgrok.engine.pipeline import tick_to_candidate
from pumpgrok.replay.clock import parse_ts_utc

MINT = "MetaMintMMMM1111111111111111111111111111111"
TICK_TS = "2026-01-01T00:10:00.000Z"
CREATED_TS = "2026-01-01T00:00:00.000Z"


def _tick(**overrides: object) -> dict[str, object]:
    tick: dict[str, object] = {
        "ts_utc": TICK_TS,
        "kind": "tick",
        "mint": MINT,
        "name": "Metadata Token",
        "metadata_uri": "https://ipfs.io/ipfs/bafkreimetadata",
        "created_ts_utc": CREATED_TS,
        "unique_buyers": 12,
        "S": 20_000_000_000,
        "T": 800_000_000_000_000,
        "complete": False,
        "source": "rpc",
    }
    tick.update(overrides)
    return tick


def _filter() -> FilterSettings:
    return FilterSettings()


def test_portal_shaped_tick_maps_metadata_uri() -> None:
    token = tick_to_candidate(_tick())
    assert token.name == "Metadata Token"
    assert token.image_uri is None
    assert token.metadata_uri == "https://ipfs.io/ipfs/bafkreimetadata"
    assert token.has_metadata
    assert token.unique_buyers == 12
    assert token.created_timestamp == parse_ts_utc(CREATED_TS)


def test_portal_shaped_tick_passes_the_filter() -> None:
    token = tick_to_candidate(_tick())
    assert passes_filter(token, _filter(), parse_ts_utc(TICK_TS)) == (True, "ok")


def test_name_without_any_pointer_still_fails_closed() -> None:
    tick = _tick()
    del tick["metadata_uri"]
    token = tick_to_candidate(tick)
    assert not token.has_metadata
    assert passes_filter(token, _filter(), parse_ts_utc(TICK_TS)) == (False, "no_metadata")


def test_pointer_without_name_still_fails_closed() -> None:
    tick = _tick()
    del tick["name"]
    token = tick_to_candidate(tick)
    assert not token.has_metadata
    assert passes_filter(token, _filter(), parse_ts_utc(TICK_TS)) == (False, "no_metadata")


def test_image_uri_tick_still_passes_as_before() -> None:
    tick = _tick()
    del tick["metadata_uri"]
    tick["image_uri"] = "fixture://smoke/alpha.png"
    token = tick_to_candidate(tick)
    assert token.has_metadata
    assert passes_filter(token, _filter(), parse_ts_utc(TICK_TS)) == (True, "ok")
