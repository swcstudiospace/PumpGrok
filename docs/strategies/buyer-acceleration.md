# Example strategy: buyer_acceleration

One of the three trade-flow strategies added in PR #223
(`src/pumpgrok/strategies/flow.py`). It looks for a mint whose buyer
count is suddenly growing — more distinct buyers arriving in the recent
window than the mint's own earlier baseline — and proposes a single buy.

## Signal

For each mint, over the trailing window `(t - window_seconds, t]`:

1. Count the unique buyers observed in the window.
2. Compare against the unique-buyer baseline from the preceding
   observation period for the same mint.
3. If the window count exceeds the baseline by at least `extra_buyers`,
   and the mint passes the `MemeFilter` admission gate, emit one buy
   `Intent`.

Guards, all enforced in code:

- At most one buy per mint, ever.
- Incomplete history (an observation gap larger than half the window)
  clears the mint's history; it must re-qualify from scratch.
- Buyers are counted as distinct wallets in the observed tape; the
  strategy cannot see off-tape coordination.

## Parameters

| Parameter | Default | Bounds | Meaning |
|-----------|---------|--------|---------|
| `window_seconds` | 30 | 2-600 | Trailing window for the buyer count |
| `extra_buyers` | 2 | 1-10000 | Minimum excess unique buyers over baseline |

Construction refuses any parameter set that is not exactly these two
keys with in-bounds integer values.

## Run it in paper replay

```bash
uv sync --frozen --group dev
pumpgrok replay run --fixture tests/fixtures/replay/flow --cycles 3 --json
pumpgrok run --mode paper --replay tests/fixtures/replay/flow
```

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
- On slow tapes the baseline period may contain almost no buyers, so a
  small absolute excess can fire. The `MemeFilter` minimum-unique-buyers
  threshold is the floor that keeps that honest; do not lower it to
  manufacture fires.
- No result from any replay is a promise about live markets. The desk
  refuses live mode by design.
