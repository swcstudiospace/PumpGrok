"""Human-invoked strategy backtest (REC-03).

One run through the strategy replay runtime, with no timer. The report
prints the change in marked paper equity. The v3 verb is not this module.
"""

from __future__ import annotations

import argparse
import sys

from pumpgrok.backtest.manifest import dataset_digest
from pumpgrok.backtest.profile import PaperLimits
from pumpgrok.backtest.strategy_run import DEFAULTS, run_strategy
from pumpgrok.cli.backtest import _backtest_dataset, _backtest_params
from pumpgrok.cli.codes import EXIT_OK
from pumpgrok.cli.errors import UsageError, _say
from pumpgrok.config.settings import Settings
from pumpgrok.execution.fees import PAPER_DEFAULT_FEE_MODEL, FeeModelV2
from pumpgrok.replay.fixtures import verify_manifest
from pumpgrok.strategies.registry import is_known_strategy, registered_ids
from pumpgrok.upgrade.params import ParamSet


def strategy_backtest_verb(args: argparse.Namespace, settings: Settings) -> int:
    """Evaluate one strategy or all registered signal strategies in isolation."""
    strategy_id = str(getattr(args, "strategy", "") or "")
    if strategy_id != "compare":
        _require_strategy(strategy_id)
    ids = tuple(DEFAULTS) if strategy_id == "compare" else (strategy_id,)
    dataset = _backtest_dataset(str(args.fixture))
    manifest = verify_manifest(dataset.directory)
    digest = dataset_digest(dataset.directory)
    _, mapping = _backtest_params(getattr(args, "params", None))
    try:
        paper = PaperLimits.model_validate(mapping.pop("paper")) if "paper" in mapping else None
        if paper and strategy_id not in DEFAULTS and strategy_id != "compare":
            raise ValueError("paper limits require a signal strategy")
        config = ParamSet.model_validate(mapping)
    except ValueError as exc:
        raise UsageError("invalid paper replay parameter set") from exc
    results = [
        run_strategy(dataset.directory, sid, seed=settings.replay.seed, params=config, paper=paper)
        for sid in ids
    ]
    _say(
        sys.stdout,
        (
            f"Paper replay {manifest.recorded_from_utc} to {manifest.recorded_to_utc} "
            f"({manifest.provenance or 'unspecified'}), trials={len(ids)}, "
            f"seed={settings.replay.seed}, params={config.content_hash}"
        ),
    )
    if paper:
        _say(sys.stdout, f"paper_limits={paper.model_dump_json()}")
    if digest != dataset_digest(dataset.directory):
        raise UsageError("dataset changed during comparison")
    if strategy_id == "compare":
        _say(sys.stdout, f"dataset_digest: {digest}")
        for key, value in _fee_rows():
            _say(sys.stdout, f"{key}: {value}")
        _say(sys.stdout, "strategy signals entries rejected closed wins open net_lamports")
        for row in results:
            _say(
                sys.stdout,
                f"{row.strategy_id} {len(row.intents)} {row.entries} "
                f"{row.rejected} {row.closed} {row.wins} {row.open_positions} {row.net_lamports}",
            )
    else:
        result = results[0]
        _say(
            sys.stdout,
            render_strategy_report(dataset.name, digest, strategy_id, result.net_lamports),
        )
        if strategy_id in DEFAULTS:
            _say(
                sys.stdout,
                f"signals={len(result.intents)} entries={result.entries} "
                f"rejected={result.rejected} closed={result.closed} wins={result.wins} "
                f"open={result.open_positions}",
            )
    _say(sys.stdout, "Net includes open positions at mark or cost.")
    return EXIT_OK


def render_strategy_report(
    dataset_name: str,
    digest: str,
    strategy_id: str,
    net_lamports: int,
) -> str:
    """Deterministic markdown for one strategy run."""
    parts = ["# PumpGrok strategy backtest\n", "## Run\n"]
    run_rows = sorted(
        {
            "dataset": dataset_name,
            "dataset_digest": digest,
            "strategy_id": strategy_id,
        }.items()
    )
    parts.extend(f"{key}: {value}\n" for key, value in run_rows)
    parts.append("## Cost basis\n")
    parts.extend(f"{key}: {value}\n" for key, value in _fee_rows())
    parts.append("## Result\n")
    parts.append(f"net_lamports: {net_lamports}\n")
    parts.append("note: simulated history only\n")
    body = "".join(parts)
    body.encode("ascii")
    return body


def _require_strategy(strategy_id: str) -> None:
    if not strategy_id:
        raise ValueError("backtest --strategy requires a registered strategy id")
    if not is_known_strategy(strategy_id):
        known = ", ".join(registered_ids())
        raise ValueError(f"unknown strategy {strategy_id!r}; known: {known}")


def _fee_rows() -> tuple[tuple[str, str], ...]:
    fees = PAPER_DEFAULT_FEE_MODEL
    if not isinstance(fees, FeeModelV2):
        raise RuntimeError("strategy path requires fee model v2")
    rows = {
        "ata_rent_epoch": str(fees.ata_rent_epoch),
        "ata_rent_lamports": str(fees.ata_rent_lamports),
        "ata_rent_source": fees.ata_rent_source,
        "base_fee_lamports": str(fees.base_fee_lamports),
        "cost_basis": "fee model v2",
        "fee_model": "v2",
        "network_cost_lamports": str(fees.network_cost()),
        "venue_fee_bps": str(fees.venue_fee_bps),
    }
    return tuple(sorted(rows.items()))
