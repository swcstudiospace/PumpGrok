"""Live event source vocabulary (LIV-14, dormant).

The widened EventSource (with "live") plus the new LiveSource kind validate;
existing values keep validating; closed models still reject extras; the store
boundary still refuses "live" rows (D18-1: no live behavior reachable).
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import get_args

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pumpgrok.ledger.events import (  # noqa: E402
    EVENT_MODELS,
    EventSource,
    EventType,
    JournalNote,
    LiveSource,
    OrderPlaced,
    event_json_schemas,
    event_type_to_snake,
)
from pumpgrok.ledger.store import SOURCES  # noqa: E402


def test_event_source_includes_live() -> None:
    assert "live" in get_args(EventSource)
    assert set(get_args(EventSource)) == {"paper", "replay", "manual", "live"}


def test_live_value_validates_on_widened_models() -> None:
    note = JournalNote(source="live", seat="desk", note_kind="note", text="x")
    assert note.source == "live"
    order = OrderPlaced(
        source="live",
        order_id="o",
        decision_id="d",
        ticket_id="t",
        side="buy",
        mint="m",
        slippage_bps=1,
    )
    assert order.source == "live"
    live = LiveSource(source="live", name="venue")
    assert live.source == "live" and live.name == "venue" and live.detail == ""


def test_existing_values_still_validate() -> None:
    for value in ("paper", "replay", "manual"):
        assert JournalNote(source=value, seat="d", note_kind="note", text="x").source == value
    assert LiveSource(source="paper", name="venue").source == "paper"


def test_closed_models_still_reject_extras() -> None:
    with pytest.raises(ValidationError):
        LiveSource(source="live", name="venue", bogus_extra_field=1)
    with pytest.raises(ValidationError):
        JournalNote(source="live", seat="d", note_kind="note", text="x", bogus_extra_field=1)


def test_live_source_validates_minimally_and_round_trips() -> None:
    assert EventType.LiveSource in EVENT_MODELS
    assert EVENT_MODELS[EventType.LiveSource] is LiveSource
    assert event_type_to_snake(EventType.LiveSource) == "live_source"
    schemas = event_json_schemas()
    assert "live_source" in schemas
    assert schemas["live_source"]["properties"]["source"]["enum"] == [
        "paper",
        "replay",
        "manual",
        "live",
    ]
    assert "name" in schemas["live_source"]["required"]
    round_tripped = LiveSource(**LiveSource(source="live", name="v").model_dump())
    assert round_tripped == LiveSource(source="live", name="v")


def test_store_boundary_still_refuses_live() -> None:
    """Dormancy pin: models name "live", but the store SOURCES set stays narrow."""
    assert "live" not in SOURCES
    assert SOURCES == frozenset({"paper", "replay", "manual"})
