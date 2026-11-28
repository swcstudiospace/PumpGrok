"""Per-strategy P and live L metric families (OBS-02 D-03)."""

from __future__ import annotations

import inspect
import re

from prometheus_client import generate_latest

import pumpgrok.supervisor.metrics_events as mod
from pumpgrok.supervisor.metrics import NINE_FAMILIES, build_registry
from pumpgrok.supervisor.metrics_events import (
    STRATEGY_FAMILIES,
    STRATEGY_LIVE_L_TOTAL,
    STRATEGY_P_TOTAL,
    STRATEGY_STAGE,
    EventMetrics,
    build_event_registry,
)


def test_strategy_families_registered_in_event_mode() -> None:
    registry = build_registry()
    metrics = EventMetrics(registry=registry)
    metrics.strategy_p_total.labels(strategy="s1").inc()
    metrics.strategy_l_total.labels(strategy="s1").inc()
    metrics.strategy_stage.labels(strategy="s1", stage="PAPER").inc()
    names = {sample.name for family in registry.collect() for sample in family.samples}
    assert any(STRATEGY_P_TOTAL in n for n in names)
    assert any(STRATEGY_LIVE_L_TOTAL in n for n in names)
    assert any(STRATEGY_STAGE in n for n in names)


def test_nine_families_unchanged() -> None:
    assert len(NINE_FAMILIES) == 9
    assert len(set(NINE_FAMILIES)) == 9
    assert set(STRATEGY_FAMILIES) == {STRATEGY_P_TOTAL, STRATEGY_LIVE_L_TOTAL, STRATEGY_STAGE}
    assert not (set(STRATEGY_FAMILIES) & set(NINE_FAMILIES))


def test_strategy_labels_are_ids_only() -> None:
    registry = build_registry()
    metrics = EventMetrics(registry=registry)
    metrics.strategy_p_total.labels(strategy="s1").inc()
    metrics.strategy_l_total.labels(strategy="s1").inc()
    metrics.strategy_stage.labels(strategy="s1", stage="PAPER").inc()
    text = generate_latest(registry).decode("utf-8")
    assert STRATEGY_P_TOTAL in text
    assert STRATEGY_LIVE_L_TOTAL in text
    assert STRATEGY_STAGE in text
    assert "strategy" in text


def test_strategy_families_absent_in_cadence() -> None:
    assert build_event_registry("cadence") is None


def test_no_skipped() -> None:
    src = inspect.getsource(mod)
    assert "pytest.skip" not in src
    assert "pytest.mark.skip" not in src


def test_strategy_helpers_increment_families() -> None:
    registry = build_registry()
    metrics = EventMetrics(registry=registry)
    metrics.note_strategy_performance("s1")
    metrics.note_strategy_performance("s1")
    metrics.note_strategy_live("s1")
    metrics.note_stage_transition("s1", "PAPER")
    counts: dict[str, float] = {}
    for family in registry.collect():
        for sample in family.samples:
            counts[sample.name] = counts.get(sample.name, 0.0) + float(sample.value)
    assert counts.get(STRATEGY_P_TOTAL, 0.0) == 2.0
    assert counts.get(STRATEGY_LIVE_L_TOTAL, 0.0) == 1.0
    assert counts.get(STRATEGY_STAGE + "_total", 0.0) == 1.0


def test_strategy_exposition_labels_are_ids_only() -> None:
    registry = build_registry()
    metrics = EventMetrics(registry=registry)
    metrics.note_strategy_performance("s1")
    metrics.note_strategy_live("s1")
    metrics.note_stage_transition("s1", "PAPER")
    text = generate_latest(registry).decode("utf-8")
    label_names: dict[str, set[str]] = {}
    for line in text.splitlines():
        if line.startswith("#") or "{" not in line:
            continue
        family, _, rest = line.partition("{")
        labels, _, _ = rest.partition("}")
        names = set(re.findall(r"(\w+)=", labels))
        label_names.setdefault(family, set()).update(names)
    assert label_names.get(STRATEGY_P_TOTAL) == {"strategy"}
    assert label_names.get(STRATEGY_LIVE_L_TOTAL) == {"strategy"}
    assert label_names.get(STRATEGY_STAGE + "_total") == {"strategy", "stage"}
