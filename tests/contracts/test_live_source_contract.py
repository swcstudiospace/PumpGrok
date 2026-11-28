"""Live-source contract surface (LIV-14): the generated live_source schema.

live_source.schema.json exists and is byte-identical to the generator's render
of its model; no pre-existing event schema was deleted or renamed; every
pre-existing schema carries the widened source enum.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pumpgrok.ledger.events import event_json_schemas  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
EVENTS_DIR = REPO_ROOT / "contracts" / "events"
SCHEMA_DRAFT = "https://json-schema.org/draft/2020-12/schema"
WIDENED_SOURCE_ENUM = ["paper", "replay", "manual", "live"]


def _render(schema: dict) -> str:
    """Byte-stable render; must match scripts/generate-event-schemas.py."""
    return json.dumps({"$schema": SCHEMA_DRAFT, **schema}, indent=2, ensure_ascii=False) + "\n"


def test_live_source_schema_exists_and_matches_generated_output() -> None:
    path = EVENTS_DIR / "live_source.schema.json"
    assert path.is_file(), "additive LiveSource kind must ship its contract schema"
    generated = event_json_schemas()["live_source"]
    assert path.read_text(encoding="utf-8") == _render(generated)
    parsed = json.loads(path.read_text(encoding="utf-8"))
    assert parsed["properties"]["source"]["enum"] == WIDENED_SOURCE_ENUM
    assert "name" in parsed["required"]
    assert "detail" not in parsed["required"]
    assert parsed["additionalProperties"] is False


def test_no_event_schema_deleted_renamed_or_added_unexpectedly() -> None:
    expected = {f"{name}.schema.json" for name in event_json_schemas()}
    actual = {p.name for p in EVENTS_DIR.glob("*.schema.json")}
    assert actual == expected
    assert "live_source.schema.json" in actual


def test_existing_schemas_carry_widened_source_enum() -> None:
    for name, generated in event_json_schemas().items():
        if name == "live_source":
            continue
        path = EVENTS_DIR / f"{name}.schema.json"
        assert path.is_file(), f"{path.name} must not be deleted or renamed"
        parsed = json.loads(path.read_text(encoding="utf-8"))
        assert parsed["properties"]["source"]["enum"] == WIDENED_SOURCE_ENUM, path.name
        assert parsed == json.loads(_render(generated)), path.name
