"""PRM-02 / D17-3: the remaining fail-closed paths of the thresholds loader, and the
paper-record verdict the promotion stage machine relies on.

The loader must refuse a file whose values cannot be read, not fall back to a default.
The verdict must name every threshold a record misses, and a record with no losing closes
has no finite profit factor, so it never passes.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from pumpgrok.config.settings import ConfigError
from pumpgrok.promotion.thresholds import (
    DEFAULT_THRESHOLDS_PATH,
    PaperRecord,
    PromotionThresholds,
    default_thresholds_path,
    evaluate_paper_record,
    load_thresholds,
)

GOOD = (
    "[promotion.thresholds]\n"
    "min_paper_days = 14\n"
    "min_closed_trades = 50\n"
    'min_profit_factor = "1.20"\n'
    'max_drawdown_fraction = "0.15"\n'
)

THRESHOLDS = PromotionThresholds(
    min_paper_days=14,
    min_closed_trades=50,
    min_profit_factor=Decimal("1.20"),
    max_drawdown_fraction=Decimal("0.15"),
)


def _write(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "thresholds.toml"
    path.write_text(body, encoding="utf-8")
    return path


def _record(**overrides: object) -> PaperRecord:
    fields: dict[str, object] = {
        "window_start": "2026-01-01T00:00:00Z",
        "paper_days": 14,
        "closed_trades": 50,
        "gains_lamports": 150,
        "losses_lamports": 100,
        "max_drawdown_fraction": 0.10,
    }
    fields.update(overrides)
    return PaperRecord(**fields)  # type: ignore[arg-type]


# --------------------------------------------------------------------------- loader


def test_default_path_is_the_packaged_file() -> None:
    assert default_thresholds_path() == DEFAULT_THRESHOLDS_PATH
    assert default_thresholds_path().is_file()


def test_a_missing_file_refuses_to_load(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        load_thresholds(tmp_path / "absent.toml")


def test_a_non_decimal_ratio_refuses_to_load(tmp_path: Path) -> None:
    body = GOOD.replace('min_profit_factor = "1.20"', 'min_profit_factor = "one point two"')
    with pytest.raises(ConfigError) as excinfo:
        load_thresholds(_write(tmp_path, body))
    assert "min_profit_factor" in str(excinfo.value)


def test_a_thresholds_value_that_is_not_a_table_refuses_to_load(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as excinfo:
        load_thresholds(_write(tmp_path, "[promotion]\nthresholds = 5\n"))
    assert "section missing" in str(excinfo.value)


@pytest.mark.parametrize("key", ["min_profit_factor", "max_drawdown_fraction"])
def test_a_missing_ratio_refuses_to_load(tmp_path: Path, key: str) -> None:
    body = "".join(line + "\n" for line in GOOD.splitlines() if not line.startswith(key))
    with pytest.raises(ConfigError) as excinfo:
        load_thresholds(_write(tmp_path, body))
    assert key in str(excinfo.value)


def test_a_boolean_count_refuses_to_load(tmp_path: Path) -> None:
    body = GOOD.replace("min_paper_days = 14", "min_paper_days = true")
    with pytest.raises(ConfigError) as excinfo:
        load_thresholds(_write(tmp_path, body))
    assert "min_paper_days" in str(excinfo.value)


def test_stricter_values_load_as_written(tmp_path: Path) -> None:
    body = (
        "[promotion.thresholds]\n"
        "min_paper_days = 30\n"
        "min_closed_trades = 120\n"
        'min_profit_factor = "1.50"\n'
        'max_drawdown_fraction = "0.10"\n'
    )
    loaded = load_thresholds(_write(tmp_path, body))
    assert loaded == PromotionThresholds(
        min_paper_days=30,
        min_closed_trades=120,
        min_profit_factor=Decimal("1.50"),
        max_drawdown_fraction=Decimal("0.10"),
    )


# --------------------------------------------------------------------------- verdict


def test_a_record_at_every_threshold_passes() -> None:
    passed, reason = evaluate_paper_record(
        _record(gains_lamports=121, losses_lamports=100, max_drawdown_fraction=0.15), THRESHOLDS
    )
    assert passed is True
    assert reason == "paper record meets every threshold"


@pytest.mark.parametrize(
    ("gains", "losses"),
    [(120, 100), (6, 5), (1_200_000_000, 1_000_000_000), (36, 30)],
)
def test_a_profit_factor_exactly_at_the_floor_passes(gains: int, losses: int) -> None:
    # Regression: the ratio was a float, and float 1.2 is 1.1999... in binary, which an
    # exact comparison put below Decimal("1.20"). The live gate accepts 1.2, so promotion must.
    passed, reason = evaluate_paper_record(
        _record(gains_lamports=gains, losses_lamports=losses), THRESHOLDS
    )
    assert passed is True, reason


def test_a_record_that_misses_everything_names_every_miss() -> None:
    passed, reason = evaluate_paper_record(
        _record(
            paper_days=13,
            closed_trades=49,
            gains_lamports=100,
            losses_lamports=100,
            max_drawdown_fraction=0.2,
        ),
        THRESHOLDS,
    )
    assert passed is False
    assert reason == (
        "13 of 14 paper days; 49 of 50 closed trades; profit factor 1.00 below 1.20; "
        "drawdown 0.200 above 0.15"
    )


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"paper_days": 0}, "0 of 14 paper days"),
        ({"closed_trades": 10}, "10 of 50 closed trades"),
        ({"gains_lamports": 119, "losses_lamports": 100}, "profit factor 1.19 below 1.20"),
        ({"max_drawdown_fraction": 0.151}, "drawdown 0.151 above 0.15"),
    ],
)
def test_one_miss_is_the_whole_reason(overrides: dict[str, object], expected: str) -> None:
    passed, reason = evaluate_paper_record(_record(**overrides), THRESHOLDS)
    assert passed is False
    assert reason == expected


def test_a_record_without_losing_closes_never_passes() -> None:
    # Unbounded profit factor is not evidence of an edge (D17-3).
    passed, reason = evaluate_paper_record(
        _record(gains_lamports=10_000, losses_lamports=0), THRESHOLDS
    )
    assert passed is False
    assert reason == "profit factor undefined: no losing closes"
