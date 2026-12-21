# Example strategy: trade_flow_imbalance

One of the three trade-flow strategies added in PR #223
(`src/pumpgrok/strategies/flow.py`). It watches the balance of observed
buying versus selling on a mint and proposes a single buy when buying
dominates the recent window.

## Signal

For each mint, over the trailing window `(t - window_seconds, t]` of
observed trades:

1. Sum buy-side and sell-side trade amounts in the window.
2. Compute the buy share in basis points:
   `buy / (buy + sell) * 10000`.
3. If the buy share is at or above `imbalance_bps`, and the mint passes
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
| `imbalance_bps` | 3000 | 1-10000 | Minimum buy share, in basis points (3000 = 30 percent) |

Construction refuses any parameter set that is not exactly these two
keys with in-bounds integer values.

## Run it in paper replay

```bash
uv sync --frozen --group dev
pumpgrok replay run --fixture tests/fixtures/replay/flow --cycles 3 --json
pumpgrok run --mode paper --replay tests/fixtures/replay/flow
```

Record the strategy version id printed for the run alongside the
dataset name; together they identify exactly what was evaluated.

## Risk notes

- Flow imbalance is the easiest signal in this pack to fake: a small
  group can manufacture one-sided flow cheaply on a thin curve. Treat a
  fire as a lead for SCOUT/RISK review, not as strength.
- A 30-second window on a new launch is a handful of trades; the
  completeness rule helps, but small samples stay small samples.
- The default threshold (30 percent buy share) is deliberately low
  because this strategy is a *detector* feeding a human-gated desk, not
  an autonomous buyer. Tightening or loosening it is a research change:
  dated note under `research/`, isolated replays, human approval.
- No result from any replay is a promise about live markets. The desk
  refuses live mode by design.
