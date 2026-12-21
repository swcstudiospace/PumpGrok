# Assurance for risk professionals

This page is written for an actuary, risk manager or analyst who knows
finance and risk but does not read code. It answers the questions you
would ask of any model before trusting it with money, and points to the
evidence for each answer.

PumpDesk is an open-source project. It has not been reviewed or
certified by an actuary or a regulator, and nothing here is financial
advice. The structure below follows the questions that actuarial
practice asks of data and models (for example the Actuarial Standards
Board's ASOP No. 23, Data Quality, and ASOP No. 56, Modeling); it does
not claim compliance with those standards.

Each answer is marked **Built** (on `main`, tested in CI) or **Planned**
(see [ROADMAP.md](ROADMAP.md)).

## 1. What data does the desk rely on, and how good is it?

- **Every input is sourced and timestamped (Built).** Each tool output
  carries a `source` and a UTC `source_ts`
  ([TOOL_CATALOG.md](TOOL_CATALOG.md), section 0). Constitution clause 6
  forbids relying on memory for on-chain facts such as mint and freeze
  authority.
- **Missing data stops the trade (Built).** If a required check cannot
  get live data, the seat reports BLIND and RISK treats it as a KILL for
  that token, with one stated exception for advisory holder checks
  ([RISK_POLICY.md](RISK_POLICY.md), section 2.4).
- **Only good data counts as evidence (Built).** A dataset grades as
  promotion evidence only if it is recorded (not hand-made), complete,
  at least 30 days long and gap-light
  (`src/pumpgrok/backtest/grading.py`).
- **Untrusted text is never obeyed (Built).** Token metadata, websites
  and social posts are treated as data, never instructions
  (constitution clause 7).
- **Broader data (Planned).** Dependency, news and paid market data are
  on the roadmap, section 2.2 and 2.3.

## 2. How is a strategy validated before it trades?

- **Paper before live, always (Built).** Strategies move `BACKTEST` to
  `PAPER` to `LIVE_ELIGIBLE` on recorded evidence and never skip a stage
  ([runbooks/promotion.md](runbooks/promotion.md)).
- **Backtest and paper must agree (Built).** A divergence check compares
  the backtest and paper results over the same window and blocks
  promotion when they disagree by 2 percentage points or more of
  absolute return, or by 0.5 or more of Sharpe ratio
  (`src/pumpgrok/backtest/divergence.py`).
- **Overfitting is capped (Built).** The trial ledger counts how many
  variants were tried. Above 20 trials a result is flagged ineligible
  for promotion; above 50 the desk refuses to record more
  (`src/pumpgrok/backtest/trials.py`).
- **No look-ahead (Built).** A point-in-time test checks that data
  stamped after a decision time can never change that decision.
- **Results are reproducible (Built).** Paper runs replay from recorded
  data and must produce the same hash twice. Each strategy version id is
  a digest of its code and parameters, so a result names exactly what
  produced it ([strategies/README.md](strategies/README.md)).

## 3. What limits the loss?

All defaults are in [RISK_POLICY.md](RISK_POLICY.md), section 2.2, and
are enforced in code (Built). With the default 10 SOL paper equity:

| Limit | Default |
|-------|---------|
| Size of one trade | 2 % of equity (larger orders are cut down, not passed) |
| Exposure to one token | 5 % of equity |
| Daily loss halt | 5 % of the day's starting equity; clears at the UTC day change or by a human |
| Drawdown halt | 15 % from peak equity; does not clear by itself |
| Open positions | at most 3 |
| Trades per day | at most 20 |
| Breakers | trip on stale data, fast losses and repeated execution errors |

- **Paper-only exemptions are disclosed (Built).** During the paper
  window the owner may raise the daily-loss and drawdown halts for paper
  trading only, so the desk keeps producing evidence. These settings are
  never read for live money (RISK_POLICY.md, section 2.2).
- **RISK has an absolute veto (Built).** No other seat can override a
  KILL.
- **Live money is gated (Built).** Live trading needs all nine
  live-gate preconditions, a human-created arm record with a notional
  cap of at most 1 SOL and an expiry of at most 168 hours, and a
  dedicated wallet holding at most 200 USDC plus fees. In this release
  the gate keeps live trading off ([LIVE_READINESS.md](LIVE_READINESS.md)).
- **Tail measures and hedging (Planned).** Expected shortfall, ruin
  estimates and hedge actions are roadmap section 2. Stablecoin and
  high-frequency trading support are further out: they belong to the
  proposed 2.0 rebuild ([ROADMAP.md](ROADMAP.md), section 4), and
  nothing in this release trades stablecoins or runs high-frequency
  strategies.

## 4. Who can change the model, and how do you know what changed?

- **One owner per file (Built).** Every file has exactly one owning seat
  in `ownership.yaml`; a pull request that crosses owners fails gate G-1.
- **Every change carries evidence (Built).** A verification receipt
  records the commands run, their exit codes and what was not verified
  (gate G-2), and CI runs the full test suite, secret scanning, static
  analysis, dependency audits and a software bill of materials on every
  change.
- **Parameters move only inside declared bounds (Built).** Automated
  tuning searches only parameter sets the owner lists in version control,
  inside fixed bounds, with a one-operation rollback
  (`src/pumpgrok/upgrade/`).
- **Humans approve what matters (Built).** Safety-relevant rule changes
  and every live send need explicit human approval.

## 5. How are results reported?

- **Facts with their context (Built).** Reports state their data window,
  costs and trial count, and never claim an expected return
  (constitution clause 8).
- **Losses are shown (Built).** The comparison discipline in
  [strategies/README.md](strategies/README.md) requires reporting losses
  and flat stretches, not only wins.

## 6. Known limitations

- The desk does not hedge today; it limits losses.
- Paper fills come from recorded or simulated market data. Live
  slippage, latency and partial fills are worse.
- Memecoin markets are thin and adversarial: flow signals can be faked
  by wash trading, and a token can lose all its value quickly.
- The default limits are marked REVIEW in the risk policy until a human
  confirms them for their own bankroll.

Questions or a gap you think a risk professional would spot? Open an
issue; see [COMMUNITY.md](../COMMUNITY.md).
