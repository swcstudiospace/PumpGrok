"""Entry price admission must fail closed unless provenance is verified replay.

The paper-entry gate (OD-04, approved by human:Ove 2026-12-01) additionally
admits live RPC reads for paper entries; its pins live in the middle of this
file and leave the strict gate's pins untouched. The paper-mark gate
(approved by human:Ove 2026-12-13) does the same for paper marks; its pins
live at the bottom.
"""

from __future__ import annotations

import pytest

from pumpgrok.tools.onchain import curve_layout
from pumpgrok.tools.onchain.curve_layout import (
    CurveProvenance,
    paper_entry_price_allowed,
    paper_mark_price_allowed,
    rpc_curve_price_allowed,
)

NON_REPLAY_PROVENANCES = [
    CurveProvenance.UNVERIFIED_FIXTURE,
    CurveProvenance.LIVE_RPC,
    CurveProvenance.UNKNOWN,
]


@pytest.mark.parametrize("provenance", NON_REPLAY_PROVENANCES)
def test_non_replay_snapshot_labelled_fixture_is_refused(provenance: CurveProvenance) -> None:
    assert rpc_curve_price_allowed(curve_source="fixture", provenance=provenance) is False


def test_verified_replay_provenance_is_admitted() -> None:
    assert (
        rpc_curve_price_allowed(curve_source="fixture", provenance=CurveProvenance.VERIFIED_REPLAY)
        is True
    )


@pytest.mark.parametrize(
    "source",
    ["unknown_live_feed", "solana_rpc", "rpc:verified", "RPC", "rpc", "rest", "pumpportal"],
)
def test_unknown_source_is_refused_even_with_verified_replay(source: str) -> None:
    assert (
        rpc_curve_price_allowed(curve_source=source, provenance=CurveProvenance.VERIFIED_REPLAY)
        is False
    )


@pytest.mark.parametrize("source", ["unknown_live_feed", "rpc", "rest", "pumpportal", "fixture"])
def test_unknown_provenance_is_refused_for_any_source(source: str) -> None:
    assert rpc_curve_price_allowed(curve_source=source, provenance=CurveProvenance.UNKNOWN) is False


def test_live_rpc_is_refused_even_with_verified_layout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(curve_layout, "LAYOUT_STATUS", "VERIFIED")
    assert rpc_curve_price_allowed(curve_source="rpc", provenance=CurveProvenance.LIVE_RPC) is False


def test_provenance_argument_is_required() -> None:
    with pytest.raises(TypeError):
        rpc_curve_price_allowed(curve_source="fixture")  # type: ignore[call-arg]


# --- OD-04 paper-entry gate: live RPC admitted for paper entries only. ---


def test_paper_entry_admits_live_rpc() -> None:
    assert (
        paper_entry_price_allowed(curve_source="rpc", provenance=CurveProvenance.LIVE_RPC) is True
    )


def test_paper_entry_admits_verified_replay() -> None:
    assert (
        paper_entry_price_allowed(
            curve_source="fixture", provenance=CurveProvenance.VERIFIED_REPLAY
        )
        is True
    )


@pytest.mark.parametrize(
    "source",
    ["unknown_live_feed", "solana_rpc", "rpc:verified", "RPC", "fixture", "rest", "pumpportal"],
)
def test_paper_entry_refuses_live_rpc_under_any_other_label(source: str) -> None:
    assert (
        paper_entry_price_allowed(curve_source=source, provenance=CurveProvenance.LIVE_RPC) is False
    )


@pytest.mark.parametrize(
    "provenance",
    [CurveProvenance.UNVERIFIED_FIXTURE, CurveProvenance.UNKNOWN],
)
@pytest.mark.parametrize("source", ["rpc", "fixture", "rest", "pumpportal"])
def test_paper_entry_refuses_unverified_provenance(
    provenance: CurveProvenance, source: str
) -> None:
    assert paper_entry_price_allowed(curve_source=source, provenance=provenance) is False


@pytest.mark.parametrize(
    "source",
    ["unknown_live_feed", "solana_rpc", "rpc:verified", "RPC", "rpc", "rest", "pumpportal"],
)
def test_paper_entry_refuses_verified_replay_under_a_non_fixture_label(source: str) -> None:
    assert (
        paper_entry_price_allowed(curve_source=source, provenance=CurveProvenance.VERIFIED_REPLAY)
        is False
    )


def test_paper_entry_provenance_argument_is_required() -> None:
    with pytest.raises(TypeError):
        paper_entry_price_allowed(curve_source="rpc")  # type: ignore[call-arg]


# --- Paper-mark gate (human:Ove, 2026-12-13): live RPC admitted for paper
# --- marks only. The strict gate above still refuses the live pair, so a
# --- caller that has not opted into this gate (graduation) is unaffected.


def test_paper_mark_admits_live_rpc() -> None:
    assert paper_mark_price_allowed(curve_source="rpc", provenance=CurveProvenance.LIVE_RPC) is True


def test_paper_mark_admits_verified_replay() -> None:
    assert (
        paper_mark_price_allowed(curve_source="fixture", provenance=CurveProvenance.VERIFIED_REPLAY)
        is True
    )


@pytest.mark.parametrize(
    "source",
    ["unknown_live_feed", "solana_rpc", "rpc:verified", "RPC", "fixture", "rest", "pumpportal"],
)
def test_paper_mark_refuses_live_rpc_under_any_other_label(source: str) -> None:
    assert (
        paper_mark_price_allowed(curve_source=source, provenance=CurveProvenance.LIVE_RPC) is False
    )


@pytest.mark.parametrize(
    "provenance",
    [CurveProvenance.UNVERIFIED_FIXTURE, CurveProvenance.UNKNOWN],
)
@pytest.mark.parametrize("source", ["rpc", "fixture", "rest", "pumpportal"])
def test_paper_mark_refuses_unverified_provenance(provenance: CurveProvenance, source: str) -> None:
    assert paper_mark_price_allowed(curve_source=source, provenance=provenance) is False


@pytest.mark.parametrize(
    "source",
    ["unknown_live_feed", "solana_rpc", "rpc:verified", "RPC", "rpc", "rest", "pumpportal"],
)
def test_paper_mark_refuses_verified_replay_under_a_non_fixture_label(source: str) -> None:
    assert (
        paper_mark_price_allowed(curve_source=source, provenance=CurveProvenance.VERIFIED_REPLAY)
        is False
    )


def test_paper_mark_provenance_argument_is_required() -> None:
    with pytest.raises(TypeError):
        paper_mark_price_allowed(curve_source="rpc")  # type: ignore[call-arg]
