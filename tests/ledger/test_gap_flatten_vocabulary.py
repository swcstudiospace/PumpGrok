"""gap_flatten close-reason vocabulary (BT-11 follow-up to PR #197).

The gap policy books real PositionClosed rows with reason ``gap_flatten``
(PaperAdapter.flatten_at_gap, PR #194), and the replay tests pin those rows,
but the ledger event vocabulary in ledger/events.py never listed the value:
the PositionClosed reason description named every other close reason the
desk books. This test pins the vocabulary entry and its agreement with the
generated contract schema, so the omission cannot silently recur.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pumpgrok.ledger.events import PositionClosed, event_json_schemas

REPO_ROOT = Path(__file__).resolve().parents[2]


def _reason_description() -> str:
    field = PositionClosed.model_fields["reason"]
    assert field.description is not None
    return field.description


def test_gap_flatten_is_in_the_close_reason_vocabulary() -> None:
    reasons = [part.strip() for part in _reason_description().split("|")]
    assert "gap_flatten" in reasons
    # The full booked vocabulary stays listed: nothing was dropped to add it.
    assert reasons == [
        "stop_loss",
        "take_profit",
        "trailing_stop",
        "max_hold",
        "rug_alert",
        "kill_flatten",
        "blind_flatten",
        "gap_flatten",
        "graduated",
        "manual",
    ]


def test_gap_flatten_close_validates() -> None:
    closed = PositionClosed(
        source="replay",
        mint="m",
        price_exit="0.00005800",
        proceeds_lamports=1,
        realized_pnl_lamports=-1,
        reason="gap_flatten",
    )
    assert closed.reason == "gap_flatten"


def test_contract_schema_carries_the_same_vocabulary() -> None:
    schema = event_json_schemas()["position_closed"]
    assert schema["properties"]["reason"]["description"] == _reason_description()
    on_disk = json.loads(
        (REPO_ROOT / "contracts" / "events" / "position_closed.schema.json").read_text(
            encoding="utf-8"
        )
    )
    assert on_disk["properties"]["reason"]["description"] == _reason_description()
