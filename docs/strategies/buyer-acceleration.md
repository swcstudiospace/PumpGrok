# Example strategy: buyer_acceleration

One of the trade-flow strategies in `src/pumpgrok/strategies/flow.py`
(added in PR #223). It looks for a mint whose buyer count is suddenly
growing (more new buyers arriving in the latest window than in the
window before it) and proposes a single buy.

## Signal

For each mint, over two equal trailing windows ending at `t` (so the
strategy needs `2 * window_seconds` of history):

1. Read the mint's cumulative unique-buyer counter at the start, the
   middle and the end of that span.
2. New buyers in the latest window = end - middle; new buyers in the
   window before it = middle - start.
3. If the latest window's new buyers exceed the earlier window's by at
   least `extra_buyers`, and the mint passes the `MemeFilter` admission
   gate, emit one buy `Intent`.

Guards, all enforced in code:

- At most one buy per mint, ever.
- Incomplete history (an observation gap larger than half the window)
  clears the mint's history; it must re-qualify from scratch.
- A drop in the cumulative buyer counter resets the mint's history.
- Buyers are counted as distinct wallets by the recorded data's
  counter; the strategy cannot see off-tape coordination.

## Parameters

| Parameter | Default | Bounds | Meaning |
|-----------|---------|--------|---------|
| `window_seconds` | 30 | 2-600 | Length of each of the two windows compared |
| `extra_buyers` | 2 | 1-10000 | Minimum excess of new buyers in the latest window over the window before it |

Construction refuses any parameter set that is not exactly these two
keys with in-bounds integer values.

## Run it in paper replay

```bash
uv sync --frozen --group dev
uv run pumpgrok backtest --mode paper --fixture flow \
    --params tests/fixtures/replay/flow/params.json --strategy buyer_acceleration
```

The command replays the bundled 15-minute `flow` recording in a fresh,
isolated paper ledger and prints the dataset digest, the cost basis and
the result, including losses. Use `--strategy compare` to run all eight
signal strategies side by side ([PAPER_FLOW.md](../PAPER_FLOW.md)).

Compare against `trade_flow_imbalance` on the same dataset and window
before preferring either; the desk's rule is isolated replays, one
change at a time, results recorded with their strategy version ids.

## Risk notes

- Unique-buyer counts resist single-wallet spoofing better than raw
  volume, but Sybil wallets are cheap: a coordinated group can still
  manufacture acceleration. The signal is a lead, not a verdict.
- Acceleration says nothing about who the buyers are or whether early
  holders are distributing into them; WHALE and RUG review exists
  precisely for that question.
- On slow tapes the earlier window may contain almost no new buyers, so
  a small absolute excess can fire. The `MemeFilter` minimum-unique-buyers
  threshold is the floor that keeps that honest; do not lower it to
  manufacture fires.
- No result from any replay is a promise about live markets. In this
  release the desk refuses live mode (`run --mode live` exits 3).
