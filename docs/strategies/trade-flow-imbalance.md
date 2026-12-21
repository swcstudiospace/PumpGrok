# Example strategy: trade_flow_imbalance

One of the trade-flow strategies in `src/pumpgrok/strategies/flow.py`
(added in PR #223). It watches the balance of observed buying versus
selling on a mint and proposes a single buy when net buying dominates
the recent window.

## Signal

For each mint, over the trailing window `(t - window_seconds, t]` of
observed trades:

1. Sum the executed buy and sell amounts in the window
   (`buy_lamports` and `sell_lamports` on each observation).
2. If there were no buys, stop. Otherwise compute the net imbalance in
   basis points: `(buy - sell) * 10000 // (buy + sell)`.
3. If the imbalance is at or above `imbalance_bps`, and the mint passes
   the `MemeFilter` admission gate, emit one buy `Intent`.

Guards, all enforced in code:

- At most one buy per mint, ever (the strategy remembers fired mints).
- The window history must be complete: an observation gap larger than
  half the window clears the history and the mint must re-qualify.
- Cumulative counters are read as-of the tick, never from the future.

## Parameters

| Parameter | Default | Bounds | Meaning |
|-----------|---------|--------|---------|
| `window_seconds` | 30 | 2-600 | Trailing window for the flow sums |
| `imbalance_bps` | 3000 | 1-10000 | Minimum net imbalance, in basis points (3000 means net buying of 30 percent of the window's traded SOL, that is buys at least 65 percent of it) |

Construction refuses any parameter set that is not exactly these two
keys with in-bounds integer values.

## Run it in paper replay

```bash
uv sync --frozen --group dev
uv run pumpgrok backtest --mode paper --fixture flow \
    --params tests/fixtures/replay/flow/params.json --strategy trade_flow_imbalance
```

The command replays the bundled 15-minute `flow` recording in a fresh,
isolated paper ledger and prints the dataset digest, the cost basis and
the result, including losses. Use `--strategy compare` to run all eight
signal strategies side by side ([PAPER_FLOW.md](../PAPER_FLOW.md)).

Record the dataset digest and the parameter hash the run prints, with
the strategy id and the commit you ran; together they identify exactly
what was evaluated.

## Risk notes

- Flow imbalance is the easiest signal in this pack to fake: a small
  group can manufacture one-sided flow cheaply on a thin curve. Treat a
  fire as a lead for SCOUT/RISK review, not as strength.
- A 30-second window on a new launch is a handful of trades; the
  completeness rule helps, but small samples stay small samples.
- The default threshold (net buying of 30 percent, buys at least 65
  percent of the window's traded SOL) is deliberately moderate because
  this strategy is a *detector* feeding a human-gated desk, not an
  autonomous buyer. Tightening or loosening it is a research change:
  dated note under `research/`, isolated replays, human approval.
- No result from any replay is a promise about live markets. In this
  release the desk refuses live mode (`run --mode live` exits 3).
