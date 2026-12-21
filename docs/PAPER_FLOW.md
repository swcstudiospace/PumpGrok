# PumpDesk paper strategy comparison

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
PumpDesk's 85 SOL reference to whole basis points, capped at completion.
Use independent replay aliases for mints in each window. Drop wallet
addresses and metadata. The archive timestamps blocks, so these results
cannot measure actual feed or transaction latency.

## Continuous paper experiment

Run the seven signals through the supervisor on the bundled short recording.

```bash
export PYTHONPATH="$PWD/src:$PWD"
uv run pumpgrok backtest --mode paper --fixture flow --strategy compare --params tests/fixtures/replay/flow/optimized.json
```

Use `--strategy combined_flow` to replay just the new signal. The optional
`paper` section is specific to the strategy replay command and is excluded
from promotion. The command prints its values beside the parameter hash.
The tight daily limit of 10 is independent of the 8640-second minimum
between admitted signals. A refused attempt still consumes a signal slot.
Allowing only one opportunity in a 15-minute fixture is intentional.

Combined flow requires all conditions at the same observation. The last 30
seconds must have at least 1 SOL of buys, net buys of at least 30% of total
traded SOL, a gain of at least 50 basis points of curve progress and a spot
price increase of at least 350 basis points. New buyers must exceed the
previous 30 seconds by at least two. Missing observations, a buyer counter
reset or a gap over 15 seconds reset the history. The price move is a
backward-looking hurdle. It cannot guarantee that future proceeds cover
costs. The launch filter and normal execution risk checks still apply.

The candidate uses a 15% stop, 40% take profit, 12% trailing stop, 90-second
maximum hold and 5-second poll. The previous replay already checked every
5-second observation. It did not wait 15 seconds between observations.
Historical results above predate the corrected slippage rejection handling.

### 2026-09-08 to 2026-10-07 UTC

Local research using [Slinky21 Pumpfun v2](https://huggingface.co/datasets/Slinky21/Pumpfun_v2_dataset/tree/5e7101aa39db6d16b6f05335d1ec9e0be8d03bc4)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). These trials
use the full archive window, separate from the bundled 15-minute CLI example.
Filtered, deduplicated and anonymized same-UTC-day standard SOL launches.
Excluded Mayhem. Aggregated 65,905,416 eligible trades on 645,630 mints into
12,165,295 five-second bars by block time. Used seed 20260101, 10 SOL per
strategy, 0.01 SOL entries, at most three positions, 100 bps slippage
tolerance, 100 bps venue cost per side and 9000 lamports per transaction
plus applicable refusal fees. Deposits are refundable.

The clock spanned 720 hours with prints in 717. September 20 lacked all
prints in UTC hours 03, 05 and 06. The raw market timeline had 370 gaps
over 30 seconds. The longest lasted 10840 seconds. Replay gap rules charge
a 5% haircut on forced closes and block entries through 60 seconds after
the gap. The optimized runs had 12 gap closes. No price interpolation.
Balances and signal cooldowns carried between days. Checkpoints required a
flat book. Drawdown includes intraday marks. No account approached the
5% daily loss or 15% peak drawdown halt.

Net SOL after modeled fees. Original used only the first UTC hour per day
and marked 22 open positions at cutoff. Control used the full timeline,
corrected exits and a 20-entry daily limit reached in the first hour.
Spaced used the 10-entry cap and cooldown with the original exits.
Candidate used the same mint selections as Spaced with the revised exits.
Fill times can change with simulated latency.

| Strategy | Original | Control | Spaced | Candidate |
|---|---:|---:|---:|---:|
| Mean reversion | -0.0624 | -0.0920 | -0.1277 | -0.0880 |
| Momentum breakout | -0.2137 | -0.1854 | -0.2184 | -0.1665 |
| New launch sniper | -0.3609 | -0.3492 | -0.2290 | -0.1631 |
| Trade flow imbalance | -0.2788 | -0.2682 | -0.1616 | -0.1386 |
| Buyer acceleration | -0.1980 | -0.1924 | -0.0555 | -0.0371 |
| Bonding curve momentum | -0.2721 | -0.2983 | -0.1779 | -0.1590 |
| Combined flow | n/a | n/a | -0.1878 | -0.0981 |

All 7776 positions closed across the 20 full-window trials. All 21 control
sell slippage rejections were followed by a close. Separately, all 22
previously stuck positions closed when replayed on the original recordings.
The full-day control also changes gap handling across midnight, so its
difference from Original cannot isolate the retry change.

The original six took 1792 candidate entries versus 3584 original entries.
Their average loss per entry increased from 0.000387 to 0.000420 SOL.
The same 30 dates informed the settings. These are in-sample paper results.
No strategy gained after modeled fees and no candidate was promoted.
