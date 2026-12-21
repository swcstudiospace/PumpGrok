# Strategy pack

PumpDesk strategies are small, deterministic signal functions that run
inside the desk's paper engine. This pack documents the format the desk
already supports, the seven registered strategies, and how to evaluate a
strategy honestly. Everything here is research and paper tooling: no
strategy in this pack is a recommendation, none of it promises returns,
and past replay behaviour says nothing reliable about future markets.

## The strategy format

A strategy is a Python class in `src/pumpgrok/strategies/` that:

- **Is registered.** Only ids in the static registry
  (`strategies/registry.py`, declared in `strategies/base.py`) can be
  instantiated. Adding a strategy is a reviewed change to the registry,
  never a runtime plugin load.
- **Reads a read-only tape.** Strategies consume a `Tape`: an immutable,
  time-ordered snapshot of frozen `Tick` records (money in integer
  lamports). There is no append, no mutation, no ledger access, no
  network, and no LLM client reachable from the strategy package — the
  runtime is the only entry point (STR-05).
- **Emits intents.** A strategy returns `Intent` objects (buy/sell side,
  mint, evidence). Intents are proposals; RISK and the ticket flow decide
  what, if anything, happens next.
- **Declares bounded integer parameters.** Every parameter has declared
  `BOUNDS` (inclusive min/max) in `base.py`, mirrored in
  `upgrade_bounds.toml`. Construction refuses missing, extra, non-integer
  or out-of-bounds parameters. Parameters are never loosened silently;
  the desk's standing rule is that safety-relevant changes go back to
  the human.
- **Is versioned by content.** A strategy's version id derives from a
  digest of its source plus its parameters, so a replay result names
  exactly the code and parameters that produced it. A version id is an
  identity, never a score.

Before acting, a strategy consults a `MemeFilter` admission gate
(minimum unique buyers, minimum mint age, maximum curve progress;
thresholds flip exactly at their bounds).

## Registered strategies

Baselines (the only strategies with default exposure slices):

| Id | Signal | Parameters (bounds) |
|----|--------|---------------------|
| `legacy_screening` | The original desk screening rules | none declared |
| `momentum_breakout` | Price breakout over the tape | `breakout_bps` (0-10000) |
| `new_launch_sniper` | Very young mints only | `max_age_seconds` (0-86400) |
| `mean_reversion` | Deviation from the tape's mean | `deviation_bps` (0-10000) |

Trade-flow strategies (added in PR #223; evaluated against the baselines
in isolated paper replays). Each fires at most one buy per mint, requires
a complete observation history with no gap larger than half the window,
and reads flow over a `(t - window, t]` window:

| Id | Signal | Defaults | Parameters (bounds) |
|----|--------|----------|---------------------|
| `trade_flow_imbalance` | Buy-side share of observed trade flow in the window reaches a threshold | window 30s, 3000 bps | `window_seconds` (2-600), `imbalance_bps` (1-10000) |
| `buyer_acceleration` | Unique buyers in the window exceed the earlier baseline by a margin | window 30s, +2 buyers | `window_seconds` (2-600), `extra_buyers` (1-10000) |
| `bonding_curve_momentum` | Bonding-curve progress within the window reaches a threshold | window 30s, 50 bps | `window_seconds` (2-600), `progress_bps` (1-10000) |

Fully worked examples: [trade-flow-imbalance.md](trade-flow-imbalance.md)
and [buyer-acceleration.md](buyer-acceleration.md).

## Evaluating a strategy

The desk's comparison discipline (the `desk-strategy-lab` skill):

1. Replay first, always in paper:
   `pumpgrok run --mode paper --replay tests/fixtures/replay/<dataset>`,
   or the fixture-driven harness
   `pumpgrok replay run --fixture <dir> --cycles N --json`.
   Bundled datasets include `smoke`, `flow`, `strat-breakout`,
   `strat-launch` and `strat-reversion`.
2. Compare variants in **isolated** replays — same dataset, same window,
   one change at a time — and record the run (dataset, strategy version
   id, parameters, result) before drawing any conclusion.
3. A rule change is written into a dated file under `research/` and gets
   explicit human approval before promotion to paper trading.
4. Report what the replay actually showed, including losses and flat
   stretches. A strategy that only wins on one dataset has shown one
   dataset's worth of evidence.

## Risk notes that apply to every strategy here

- Memecoins are illiquid and adversarial: flow signals can be spoofed by
  wash trading, and a bonding curve can stall or be abandoned at any
  point. A signal is evidence, not a fact about the future.
- Replay uses recorded data. Slippage, latency and partial fills in a
  live market are worse than any fixture; the desk refuses live mode
  entirely (`run --mode live` exits 3).
- One buy per mint and bounded parameters are blast-radius controls,
  not performance features. Do not widen them to make a backtest look
  better.
