# PumpGrok paper strategy comparison

Run from the repository root after syncing the development environment.
Both recordings are bundled. Each trial uses a fresh temporary replay
ledger. No active allocations, portfolio or live settings change.

```bash
export PYTHONPATH="$PWD/src:$PWD"
uv run pumpgrok backtest --mode paper --fixture flow --params tests/fixtures/replay/flow/params.json --strategy compare
uv run pumpgrok backtest --mode paper --fixture flow-later --params tests/fixtures/replay/flow/params.json --strategy compare
```

Replace `compare` with any ID below for a single run. To retain a ledger,
call `pumpgrok.backtest.strategy_run.run_strategy` with a fresh `ledger_path`,
`seed=20260101` and the same JSON loaded as a `ParamSet`. Omitting the
research parameters restores the standard metadata filter. These recordings
lack metadata pointers, so that filter refuses entries.

## Results

Two 15-minute windows on 2026-10-15 UTC. Twelve trials, one per strategy
per window, with the same settings throughout. Each cell gives winning
closes / total closes and the change in marked equity in SOL.

| Strategy | 00:00 to 00:15 UTC | 06:00 to 06:15 UTC |
|---|---:|---:|
| new_launch_sniper | 6/20, +0.013952458 | 5/20, +0.003044845 |
| momentum_breakout | 5/20, -0.011691399 | 6/20, +0.023573934 |
| mean_reversion | 4/20, -0.020322318 | 5/20, -0.003595523 |
| trade_flow_imbalance | 6/20, -0.019471602 | 6/16, -0.002860550 |
| buyer_acceleration | 6/19, -0.001213143 | 3/12, -0.022691711 |
| bonding_curve_momentum | 6/20, -0.005228395 | 9/17, +0.016163635 |

Trade flow imbalance ended the second window with one additional open
position, included at the ledger mark or cost if unmarked. All other
positions closed. Signals can expire or fail the launch filter before
any order is attempted.

Bonding curve momentum had the strongest combined result of the new rules.
Only new launch sniper gained in both windows. These are small, correlated
samples from one day. Each trial restarted the daily risk counters. Adding
the two windows cannot reproduce a continuous session under the daily
limit. No settings were optimized or promoted.

### Sensitivity to the largest gain

Subtracting the largest winning close from each trial leaves new launch
sniper at -0.000707092 and -0.011051434 SOL, respectively. Only momentum
breakout (+0.009503586 SOL) and bonding curve momentum (+0.007664233 SOL)
remained positive in the later window under this check. All six were
negative in the earlier window. This arithmetic check holds all other trades
fixed and leaves position availability unchanged.

Across the twelve ledgers, 225 entries produced 224 closes. The 244
rejections comprised 127 concurrent-position limits, 114 daily trade
limits, two stale-data refusals and one slippage failure. That failure
cost 9000 lamports in the later launch trial. Comparing signals alone
would miss both the constraints and the cost.

## Signal and execution rules

- Trade flow imbalance requires (buy SOL - sell SOL) / total SOL of at
  least 30% in the last 30 seconds, with positive volume. Each event
  records executed `buy_lamports` and `sell_lamports` since the prior tick.
- Buyer acceleration requires at least two more new buyers in the most
  recent 30 seconds than in the preceding 30 seconds. It uses cumulative
  `unique_buyers` per mint. Counter decreases reset history.
- Bonding curve momentum requires a gain of 50 basis points of completion
  over 30 seconds in `curve_progress`, a fraction in [0, 1].
- Each new rule rejects gaps above half a window and fires at most once
  per mint. Missing evidence resets the affected window. Baselines use
  100 bps above the running low, 100 bps below the prior mean and an age
  of at most 3600 seconds. The legacy screening engine retains its
  separate `--strategy legacy_screening` path.
- The next valid observation for the mint must arrive within 15 seconds
  and pass the configured launch filter. The replay sniper uses 0.01 SOL
  per entry and a 100 bps slippage limit. The existing 1 SOL signal
  allocation supports 1000 intents at 0.001 SOL before execution sizing.
  The paper adapter uses virtual reserves, seeded confirmation latency,
  no random drops, 100 bps venue fee per side and 9000 lamports of network
  costs per transaction. The refundable ATA deposit is 1488440 lamports.
- Each trial starts at 10 SOL with the default risk budget, three concurrent
  positions and 20 entries per day. The replay-only parameters keep the
  five-buyer minimum, disable the metadata requirement, set minimum age to
  zero and set the engine's maximum curve ratio to 1. The engine screens
  virtual SOL / 85 SOL. The momentum signal uses real reserves. Exits use
  a 60-second maximum hold, 30% stop, 120% profit target and 35% trail,
  evaluated on recorded ticks.

## Recording provenance

Derived from [pumpdata.fun's public sample](https://huggingface.co/datasets/pumpdatafun/pump-fun-trades-sample/tree/979139ed1d5b827ea0c137e979d522481b97dbe8)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The derived event files retain that attribution and license.

Join the first trades shard to the launches table by mint. Include SOL
curves launched in the first ten minutes of each window. Keep successful
non-Mayhem bonding-curve trades from launch through the exclusive end of
the window, ordered by block second, slot, transaction index and sequence.
This yields 18083 trades across 173 mints and 9790 trades across 95 mints.
Tokens without a qualifying trade have no observations.

Aggregate nonempty five-second buckets per mint at the exclusive right
edge. Ties follow first occurrence in the bucket. Sum SOL lamports by
side, count distinct buying wallets cumulatively and take the last virtual
reserves (r1, r2). Floor the last real SOL reserve (r3) as a fraction of
PumpGrok's 85 SOL reference to whole basis points, capped at completion.
Use independent replay aliases for mints in each window. Drop wallet
addresses and metadata. The archive timestamps blocks, so these results
cannot measure actual feed or transaction latency.
