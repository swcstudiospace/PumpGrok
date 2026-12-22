# Expected shortfall and ruin estimates from the paper ledger

**Status: Proposed design note for issue #263. Nothing here is built yet.**

This note proposes how the planned exposure model ([ROADMAP.md](../ROADMAP.md), section 2.1) would compute expected shortfall (ES) at stated confidence levels, the probability of hitting the drawdown halt, and a ruin estimate for the configured bankroll, all from the desk's own paper-ledger history. It is a design only: formulas, the data needed, the minimum evidence, how results are reported, and the known biases. It changes no code in the current Python desk.

Nothing in this note is a claim about returns, profitability or future losses. Every estimate it describes is a summary of recorded paper history under stated assumptions, in line with constitution clause 8 (`rules/pumpgrok-team.mdc:42`): "Reports state facts with their data window, costs and trial count. No output claims an expected return."

## 1. Purpose and scope

The desk limits losses today; it does not measure its tail. The risk limits in [RISK_POLICY.md](../RISK_POLICY.md) section 2.2 say how much may be lost before the desk stops. They do not say how likely the desk is to reach those limits, or how bad a bad day has been. An actuary would ask both before sizing a reserve, and the planned hedging actions (ROADMAP 2.4: "a cash reserve sized from the tail measures in 2.1") need the answer.

In scope:

- Historical ES at 95 %, 97.5 % and 99 %, per position, per strategy and for the whole book.
- Confidence intervals for those estimates that respect dependence in the data.
- The probability of hitting the drawdown halt within a stated horizon, and a ruin estimate for the configured bankroll.
- Minimum sample sizes, below which an estimate is reported as "insufficient data" rather than as a number.
- A report section in the style of the existing daily and weekly reports, and a validation plan.

Out of scope: hedging actions (ROADMAP 2.4), the dependency graph (ROADMAP 2.2), any change to a limit, and anything that would let a tail estimate loosen a limit. ROADMAP 2.4 already says "A hedge is never a reason to loosen a limit"; the same holds for a tail estimate.

## 2. What the paper ledger provides

The ledger is a hash-chained, append-only SQLite table (`src/pumpgrok/ledger/store.py:35-83`). Each row carries `seq`, `ts_utc`, `source` (one of `paper`, `replay`, `manual`; `live` exists as a type but is not written), `correlation_id`, `type` and `payload_json`. Payload models are in `src/pumpgrok/ledger/events.py`. Money is integer lamports; prices and fractions are `Decimal` strings (R28, `events.py:1-10`).

The rows this design reads:

| Event | Fields used | Unit and granularity |
|---|---|---|
| `PositionOpened` (`events.py:151`) | `mint`, `price_entry`, `token_units`, `cost_basis_lamports`, `opened_ts_utc`, `creator`, `ticket_id` | one row per position |
| `PositionClosed` (`events.py:166`) | `mint`, `proceeds_lamports`, `realized_pnl_lamports`, `reason`, `pnl_pct`, `hold_seconds` | one row per position; `reason` is one of `stop_loss`, `take_profit`, `trailing_stop`, `max_hold`, `rug_alert`, `kill_flatten`, `blind_flatten`, `gap_flatten`, `graduated`, `manual` |
| `FillRecorded` (`events.py:126`) | `filled_lamports`, `filled_fraction`, `price_avg`, `venue_fee_lamports`, `network_cost_lamports`, `latency_s`, `curve_before_*`, `curve_after_*`, `realised_slippage_bps` | one row per fill |
| `MarkToMarket` (`events.py:183`) | `cash_lamports`, `equity_lamports`, `unrealized_lamports`, `prices_json` | every `ledger.mtm_interval_s` = 60 s (RISK_POLICY 2.2) |
| `DailyRollover` (`events.py:291`) | `day_utc`, `day_start_equity_lamports`, `open_positions` | one row per UTC day |
| `HaltSet` (`events.py:194`) | `reason` (`daily_loss`, `drawdown`, ...), `equity_lamports`, `day_start_equity_lamports` | one row per halt |
| `ConfigChanged` (`events.py:301`) | `keys_changed`, `old_hash`, `new_hash` | one row per config change |
| `OrderRejected` (`events.py:111`) | `reason`, `stage`, `fees_lamports` | one row per refused order |

Strategy attribution is not on the position rows. It lives in the sidecar table `strategy_ticket_refs (ticket_id, strategy_id, event_id)`, which is outside the hash chain (`store.py:71-77`). A closed position is attributed to a strategy by joining its `PositionOpened.ticket_id` to that table. Round-trip grouping by strategy already exists in `src/pumpgrok/backtest/roundtrip.py`, and the daily and weekly reports show a per-strategy section whose rows sum exactly to the desk total (`src/pumpgrok/reporting/strategy_section.py`).

Two further sources describe the evidence rather than the trades:

- **Grading** (`src/pumpgrok/backtest/grading.py`): a dataset is promotion evidence only if it is `recorded`, complete, at least `LONG_MIN_DAYS = 30` days long and has at most `GAP_LIGHT_MAX = 2` gaps.
- **Trial count** (`src/pumpgrok/backtest/trials.py`): each backtest run keeps `var/backtest/RUNID/trials.jsonl`; past `MAX_ELIGIBLE_TRIALS = 20` a result is ineligible for promotion, and past `MAX_ALLOWED_TRIALS = 50` recording is refused. The backtest report already prints the trial count with both limits (`src/pumpgrok/backtest/report.py:1-16`).

### 2.1 What is missing

- **No strategy id on the hash-chained rows.** Attribution depends on the sidecar join above. The estimator must report how many closed positions it could not attribute, as its own row, rather than drop them.
- **No market-regime label.** ROADMAP 2.1 asks for loss distributions "by strategy and market regime", but I found no regime field in the ledger. Regime splits stay an open question (section 10).
- **Intra-trade path only at 60 s.** The worst point of a position between entry and exit is visible only through the 60 s marks. Moves faster than that are not seen.
- **Nothing after graduation.** A position whose token graduates is force-closed at the last pre-graduation curve price with `reason=graduated`; paper results stop at graduation (docs/design/paper-engine.md, section 2.2 "Graduation").
- **No real execution.** Every fill is synthesised from bonding-curve reserves with a seeded latency draw and a fee model (docs/design/paper-engine.md sections 2.3-2.5). There is no MEV, no priority-fee auction outcome and no failed-landing behaviour beyond the modelled drop probability.
- **Denominated in SOL.** Equity is SOL. A SOL-denominated bankroll carries SOL/USD price risk that none of these estimates covers.

## 3. Loss variables and sign convention

Losses are positive: $L = -\text{PnL}$. Three loss variables are used, each normalised so that it is comparable across a growing or shrinking bankroll.

**Per position, per unit staked.** For closed position $i$ with cost basis $c_i$ and realised PnL $\pi_i$ (both lamports):

$$
\lambda_i = -\frac{\pi_i}{c_i}
$$

$\lambda_i$ is at most about 1 (the whole stake lost) plus fees. It describes a strategy's trades regardless of size.

**Per position, against the bankroll.** With $E_i$ the `equity_lamports` of the last `MarkToMarket` at or before the `PositionOpened` row:

$$
\ell_i = -\frac{\pi_i}{E_i}
$$

Because trade size is capped at `max_trade_fraction` (0.02) and a token at `max_token_fraction` (0.05) of equity (`src/pumpgrok/core/risk_budget.py:41-42`), $\ell_i$ is bounded by about 0.05 plus fees for any single position.

**Whole book, per period.** For UTC day $d$, with $E^{\text{start}}_d$ from `DailyRollover.day_start_equity_lamports` and $E^{\text{start}}_{d+1}$ the next day's value:

$$
L_d = -\frac{E^{\text{start}}_{d+1} - E^{\text{start}}_d}{E^{\text{start}}_d}
$$

This includes unrealised changes, fees and refused-order fees, because equity is cash plus marks (`src/pumpgrok/backtest/equity.py`). An intraday variant uses non-overlapping $h$-hour windows of the 60 s `MarkToMarket` series; overlapping windows are not used because they manufacture dependence.

## 4. Expected shortfall

### 4.1 Definition

For a loss $L$ and confidence level $\alpha$, value at risk is the $\alpha$-quantile, and expected shortfall is the average loss beyond it:

$$
\mathrm{ES}_\alpha(L) = \frac{1}{1-\alpha}\int_\alpha^1 \mathrm{VaR}_u(L)\,du
$$

This is the definition of Acerbi and Tasche (2002), which is coherent (in particular subadditive) for any loss distribution, including discrete ones such as a few hundred trades. For continuous distributions it equals tail value at risk and conditional VaR (Rockafellar and Uryasev, 2002); the roadmap's phrase "expected shortfall (tail value at risk)" refers to this quantity. The Basel market-risk standard uses ES at 97.5 % (BCBS, 2019).

### 4.2 Historical estimator

Sort the $n$ observed losses so that $L_{(1)} \ge L_{(2)} \ge \dots \ge L_{(n)}$, and let $k = n(1-\alpha)$. Then:

$$
\widehat{\mathrm{VaR}}_\alpha = L_{(\lfloor k \rfloor + 1)}
$$

$$
\widehat{\mathrm{ES}}_\alpha = \frac{1}{k}\left(\sum_{i=1}^{\lfloor k \rfloor} L_{(i)} + \big(k - \lfloor k \rfloor\big)\, L_{(\lfloor k \rfloor + 1)}\right)
$$

The fractional term makes the estimator consistent with the integral definition when $k$ is not a whole number (Acerbi and Tasche, 2002). No distribution is fitted: the estimate uses the recorded losses only.

Levels reported: $\alpha \in \{0.95,\ 0.975,\ 0.99\}$. Each is computed for $\lambda$ (per strategy), $\ell$ (per strategy and desk) and $L_d$ (desk).

### 4.3 Per position

For an open position $j$ held by strategy $s$ with cost basis $c_j$, the historical ES of a loss on that position is

$$
\widehat{\mathrm{ES}}_\alpha(\text{position } j) = c_j \cdot \widehat{\mathrm{ES}}_\alpha(\lambda \mid s)
$$

using the closed positions of the same strategy and configuration. This is a cohort estimate, not a model of that token.

Beside it, the report shows a **limit-implied worst case**, which needs no statistics: each open position can lose at most its cost basis plus exit fees, so the open book can lose at most $\sum_j c_j$. Under the default budget, three open positions (`max_open_positions = 3`) at up to 5 % each bound this near 15 % of equity. A stop loss (`exit.stop_loss_pct` = 30, RISK_POLICY 2.2) does not tighten this bound: a rug or a gap between 15 s exit polls can pass straight through it.

### 4.4 Aggregating across strategies

The book estimate is computed from the book's own loss series $L_d$, not by adding strategy estimates. That way the realised dependence between strategies (for example two strategies holding tokens from the same creator or launchpad) is in the estimate as it happened.

Two figures go beside it:

1. **Sum of standalone ES.** Because ES is subadditive, $\sum_s \mathrm{ES}_\alpha(L^{(s)})$ is an upper bound on the book's ES under the same data. The gap between the two is the diversification the history shows; it is not a promise that the gap persists.
2. **Euler contributions.** Let $T$ be the set of the $\lceil k \rceil$ worst days of the book. With $L_d^{(s)}$ the part of day $d$'s loss attributed to strategy $s$:

$$
\mathrm{ES}^{(s)}_\alpha \approx \frac{1}{|T|}\sum_{d \in T} L_d^{(s)}
$$

The contributions sum to the book estimate when $k$ is a whole number, exactly as the per-strategy section sums to the desk total today. Losses that no strategy owns (refused-order fees, unattributed positions) are their own row so the sum stays exact.

### 4.5 Confidence intervals: stationary bootstrap

Trade and day losses are not independent: a strategy's losses cluster when launch flow turns, and positions open together share the same minutes. An i.i.d. bootstrap would understate the uncertainty, so the design uses the stationary bootstrap of Politis and Romano (1994):

1. Resample the loss series in blocks whose lengths are geometric with mean $b$, wrapping at the end.
2. Choose $b$ with the automatic rule of Politis and White (2004), with the correction of Patton, Politis and White (2009), applied to the series being resampled. Report $b$.
3. Recompute $\widehat{\mathrm{ES}}_\alpha$ on each of $B = 10\,000$ resamples; report the 5th and 95th percentiles as a 90 % interval.
4. Draw every random number from the desk's single seeded generator (docs/design/paper-engine.md, section 4.2; default `replay.seed` 20260101), so the interval is reproducible and replays to the same bytes.

Per-trade series ($\lambda$, $\ell$) are resampled in trade-close order; the day series $L_d$ in day order. Bootstrap intervals for extreme quantiles are unreliable when only a handful of observations sit in the tail; that is the reason for the minimum sizes in 4.6, and the interval is labelled "indicative" whenever $k < 20$.

### 4.6 Minimum sample sizes

An estimate is printed as a number only if all of these hold, and as `insufficient data` with the failing reasons otherwise (the same shape as `GradeResult.reasons` in `grading.py`):

| Condition | Default (REVIEW) | Why |
|---|---|---|
| Tail count $k = n(1-\alpha) \ge 10$ | $n \ge 200$ at 95 %, $n \ge 400$ at 97.5 %, $n \ge 1000$ at 99 % | an average of fewer than 10 tail points is mostly noise |
| One configuration | all rows after the last `ConfigChanged` touching `[risk]`, `[risk.engine]`, `[exit]`, `[safety.thresholds]` or `[signal]` | the same keys restart the paper window (RISK_POLICY 3.1) |
| `source = paper` only | replay rows are a separate, labelled estimate, never pooled | replay ledgers are separate and never count toward the paper window (RISK_POLICY 3.1) |
| Data window grades as evidence | `grade(meta).eligible` | the existing evidence standard |
| Attribution coverage | at least 95 % of closed positions attributed to a strategy | otherwise per-strategy rows misstate the split |

For the day series, $n \ge 200$ days is far beyond any current paper window. In practice the desk-level 95 % day ES will read `insufficient data` for a long time, and the report should say so plainly rather than fall back to a weaker number. The per-trade series will reach the thresholds first.

## 5. Drawdown halt and ruin

### 5.1 Definitions

Let $E_t$ be MTM equity, $M_t = \max_{u \le t} E_u$ its running peak, $B_0$ the configured bankroll (`risk.paper_equity_sol`, default 10 SOL), and $\delta$ the drawdown halt fraction. The risk engine trips the halt when $(M_t - E_t)/M_t \ge \delta$ (`src/pumpgrok/risk/engine/steps.py:226-227`), and the halt never clears by itself (RISK_POLICY 2.3).

Which $\delta$: `RiskBudget.drawdown_halt_limit(mode)` returns `paper_drawdown_halt_fraction` in paper mode when it is set, and `drawdown_halt_fraction` (0.15 by default) otherwise (`risk_budget.py:106-120`). The paper history may therefore have been produced under a wider halt than live would use. Estimates computed for any live discussion use the live value, and every estimate states which $\delta$ it used and whether the paper exemption was set during the window.

Three quantities over a horizon of $H$ UTC days:

- **Halt probability** $p_{\text{halt}}(H) = \Pr\big(\exists\, t \le H : E_t \le (1-\delta) M_t\big)$.
- **Time to halt**: the median and 10th percentile of the first $t$ at which that happens, among paths that halt.
- **Ruin probability** $p_{\text{ruin}}(H)$, where ruin means equity below the level at which the smallest allowed trade no longer fits under the per-trade cap:

$$
E_t < E_{\text{ruin}} = \frac{m_{\min}}{f_{\max}}
$$

Here $m_{\min}$ is `risk.engine.min_trade_sol` and $f_{\max}$ is `risk.max_trade_fraction`. With the defaults (0.01 SOL, 0.02) this is 0.5 SOL, 5 % of a 10 SOL bankroll. Because trades are sized as fractions of equity, equity rarely reaches zero exactly; this floor is where the desk can no longer trade at all, which is the practical meaning of ruin here.

With the halt in force, ruin can only be reached if a human clears halts and trading resumes. So $p_{\text{ruin}}$ is reported for an **unhalted counterfactual** in which halts are cleared at once. The gap between "unhalted" ruin and halt probability shows how much work the halt is doing; it is not a recommendation to clear halts.

There is no finite answer without a horizon. For any process that keeps trading, a drawdown of any size occurs eventually with probability one, so every halt and ruin figure carries its $H$.

### 5.2 Monte Carlo by resampling history

Two resampling units are proposed. Both are reported; if they disagree widely, the report says so.

**Method A, day blocks (primary).** The unit is one UTC day of the MTM equity series, kept as its sequence of 60 s relative changes $g_{d,m} = E_{d,m}/E_{d,m-1}$. This keeps intraday paths, unrealised moves, fees and the effect of the daily-loss halt as they happened.

1. Build day blocks from the history (one configuration, `source=paper`).
2. For path $p = 1..N$ (default $N = 20\,000$): start at $E = B_0$, $M = B_0$; draw days with the stationary bootstrap over days (block length from 4.5) until $H$ days are drawn.
3. Apply each day's minute changes in order. After each step, update $M$ and test the halt and ruin conditions at the same 60 s cadence the engine sees.
4. Record whether and when the path halts, and, in the unhalted counterfactual, whether it reaches $E_{\text{ruin}}$.

**Method B, trades (cross-check).** The unit is one closed position's $\ell_i$ (loss against equity at entry). Days are rebuilt by drawing the number of closes per day from the history (capped at `max_trades_per_day = 20`), then that many $\ell$ values in a stationary bootstrap over trade order. Equity moves by $E \leftarrow E(1-\ell)$ at each close, and a day stops taking trades once its loss reaches the effective daily-loss halt (`daily_loss_halt_limit(mode)`), resuming at the next UTC day as the engine does. Method B sees only realised closes, so it understates intraday troughs from open positions; that is why it is the cross-check.

**Monte Carlo error.** For an estimated probability $\hat p$ from $N$ paths, report $\sqrt{\hat p (1 - \hat p)/N}$. With $N = 20\,000$ this is at most about 0.0035, small beside the sampling uncertainty of the history itself. The paths already resample history, so their spread carries part of that uncertainty; the history's shortness is the larger part and is stated, not modelled away.

**Horizon cap.** $H$ must not exceed the number of history days. A bootstrap cannot invent market states it never saw, and a 90-day horizon built from 20 days of data mostly repeats those 20 days. Default horizons (REVIEW): 14 days (the minimum paper window, RISK_POLICY 3.1) and 30 days (`LONG_MIN_DAYS`).

### 5.3 Analytic cross-checks from ruin theory

Two closed-form checks from classical ruin theory (Asmussen and Albrecher, 2010) are printed beside the simulation, clearly labelled as model-based. They treat log equity as a random walk, which ignores clustering and fat tails, so they are a sanity check only.

Let $Y_i = \ln(1 - \ell_i)$ be the log growth per closed trade, with sample mean $\hat\mu$ and variance $\hat\sigma^2$, and let $x = -\ln(1-\delta)$ be the halt distance in log terms measured from the start.

- **Brownian approximation.** The probability of ever falling $x$ below the starting level is approximately $\min\{1,\ \exp(-2\hat\mu x / \hat\sigma^2)\}$, and is 1 when $\hat\mu \le 0$.
- **Lundberg bound.** If $R > 0$ solves $\frac{1}{n}\sum_i e^{-R Y_i} = 1$, then the probability of ever falling $x$ below the start is at most $e^{-R x}$. If no positive $R$ exists, the bound is reported as `none`.

Both describe a first passage below the starting bankroll, which is the halt only until equity first makes a new peak. The simulation is the estimate; these lines exist so a reviewer can see when the simulation and a simple model disagree by an order of magnitude.

## 6. How results are reported

Each estimate is a fact about a stated window, in the style of the existing reports: ASCII only, money in SOL from integer lamports, `not-applicable` or `insufficient data` instead of a misleading zero (`backtest/report.py`, `NOT_APPLICABLE`), and an Unverified section. The proposed section, appended to the weekly report, would look like this (placeholders in angle brackets; no figures are implied):

```text
## Tail risk (paper ledger, historical; not a forecast)
data window: <first ts_utc> .. <last ts_utc> | source: paper | days: <n_days>
config hash: <new_hash of last ConfigChanged> | grade: <pass | reasons>
closed positions: <n> | attributed: <n_attr> | trial count: <t> (eligible <= 20, refused > 50)
drawdown halt used: <delta> (<live | paper exemption>) | bankroll: <B0> SOL
seed: <seed> | bootstrap: stationary, mean block <b>, B=<B>

series | level | n | k | VaR | ES | 90% interval | note
trade loss / stake | 0.95 | <n> | <k> | <v> | <es> | <lo>..<hi> | <ok | indicative | insufficient data: reasons>
trade loss / equity | 0.975 | ...
book day loss / equity | 0.99 | ...

strategy | ES contribution (book, 0.975) | standalone ES | trips
<strategy_id> | ... | ... | ...
unattributed | ... | ... | ...
book | ... | sum of standalone: ... | ...

limit-implied worst case (open book): <sum of cost bases> SOL (<pct> of equity)

horizon | P(halt) | MC s.e. | median days to halt | P(ruin, unhalted) | method
14 d | <p> | <se> | <d> | <p> | A (day blocks)
14 d | <p> | <se> | <d> | <p> | B (trades)
model check (Brownian / Lundberg, labelled model-based): <p> / <bound | none>

## Unverified
- <each bias from section 7 that applies, with what was not measured>
```

The trial count is the number of trials in the trial ledger of the run that produced the strategy's current parameter set, read from `trials.jsonl`. Where a strategy's parameters came from the bounded upgrade search (`src/pumpgrok/upgrade/`), the count of candidates evaluated is reported too, because both are selection.

## 7. Known biases

Each of these goes into the report's Unverified section whenever it applies. Most push the estimates towards understating risk.

1. **Paper fills against real execution.** Fills are computed on curve reserves after a seeded lognormal latency, with a 2 % drop probability and no tip term (docs/design/paper-engine.md 2.3-2.5). Real sends face priority-fee competition, sandwiching and other MEV, failed landings and worse partial fills; ASSURANCE.md section 6 already says "Live slippage, latency and partial fills are worse." Paper ES is a lower bound on execution loss, not an estimate of it.
2. **Liquidity-dependent exit prices.** A memecoin's exit price depends on the curve reserves at the moment of the sale, and the desk's own sale moves them. The worst exits come exactly when reserves are draining. Paper exits use recorded reserves and cannot see the counterfactual flow that a real sale would meet.
3. **Survivorship and truncation.** Graduated tokens are closed at the last curve price and leave the sample; tokens rejected by RISK or below the liquidity floor never enter it. Gaps are flattened with a 500 bps haircut (`src/pumpgrok/backtest/gaps.py`), a modelled loss rather than an observed one. The sample is the trades the desk's own filters allowed, not the market.
4. **Regime shift.** Launch volumes, venue rules and fees change. History from one regime says little about the next, and the ledger has no regime label (section 2.1).
5. **Fat tails and short history.** Memecoin losses are heavy-tailed and capped near the whole stake per position. With a few hundred trades, the worst losses that matter may not be in the sample at all. Historical ES cannot exceed the worst recorded loss; the limit-implied worst case (4.3) is printed beside it for that reason.
6. **Multiple testing across strategies and parameters.** Strategies reach `PAPER` because their backtests looked acceptable, which favours parameter sets with a benign tail in-sample. The trial cap (20 eligible, 50 refused) bounds this but does not remove it. The same logic behind the deflated Sharpe ratio (Bailey and López de Prado, 2014) and the probability of backtest overfitting (Bailey, Borwein, López de Prado and Zhu, 2017) applies to tail measures: the more variants were tried, the less a calm tail means. Estimates are computed only on paper windows after promotion, never on the tuning window, and always print the trial count.
7. **Autocorrelation and overlap.** Up to three positions are open at once and daily losses cluster. The stationary bootstrap addresses serial dependence within a series; it does not create independent evidence that is not there. The effective sample is smaller than $n$.
8. **Paper exemptions.** If `paper_daily_loss_halt_fraction` or `paper_drawdown_halt_fraction` was set, the paper desk traded through days the live desk would have sat out. Those days are in the history and in the simulated paths. Method A reproduces them as they happened; for live-facing figures, the report flags it.
9. **Mark quality.** Marks come from curve prices every 60 s; a `blind_flatten` closes at the last good mark after 300 s without a price (RISK_POLICY 2.4). Equity between marks is unknown.
10. **SOL denomination.** All figures are in SOL. They do not include SOL/USD moves, which may dominate a USD view of the same bankroll.

## 8. Validation

Every estimator is validated out of sample, rolling forward through the ledger: estimate on the window up to day $d$, test on what happened after $d$, never the reverse. This matches the desk's point-in-time rule that data stamped after a decision cannot change it (`grading.py` docstring).

- **VaR exceedances.** Count the days whose loss exceeded the forecast VaR. Kupiec's (1995) proportion-of-failures test checks the count against $1-\alpha$; Christoffersen's (1998) test checks that exceedances do not cluster.
- **ES backtest.** Acerbi and Székely (2014) propose tests for ES that need only the forecast VaR and ES and the realised losses; their second statistic,

$$
Z_2 = \sum_{t=1}^{T} \frac{L_t\, I_t}{T(1-\alpha)\,\mathrm{ES}_{\alpha,t}} - 1,
\qquad I_t = \mathbf{1}\lbrace L_t > \mathrm{VaR}_{\alpha,t} \rbrace,
$$

Here $Z_2$ has expected value zero when the ES forecast is right, and is positive when ES is understated (with losses positive). Critical values come from simulation under the forecast distribution, using the same seeded generator.
- **Exceedance residuals.** McNeil and Frey (2000): the residuals $(L_t - \mathrm{ES}_{\alpha,t})$ on exceedance days should have mean zero.
- **Comparing estimators.** ES alone is not elicitable, but VaR and ES together are (Fissler and Ziegel, 2016). A joint scoring function can rank methods A and B, or any later model, on the same out-of-sample days.
- **Halt and ruin calibration.** Realised halts are rare, so direct calibration on paper history will have little power. Calibration is instead run on replay datasets: estimate on the first part of a recorded dataset, replay the rest, and compare predicted and observed halt rates across many windows. Replay results are reported separately and never pooled with paper.

The report states the power problem plainly: with 50 test days at 97.5 %, about one exceedance is expected, and no test can tell a good model from a poor one on that. A test that passes on little data is reported as "not rejected (low power)", never as "validated".

## 9. Ownership and governance

This note does not decide which seat owns the planned module; `ownership.yaml` assigns one owner per file and RISK owns `ci/**`, `contracts/**` and the risk policy (RISK_POLICY, preamble). The estimates are model output under ROADMAP 2.5 ("Model governance for every pricing and hedging model in this layer, following ASSURANCE.md"). Whatever owns them, the following hold:

- Estimates are read-only reporting. No estimate sets, raises or clears a limit, a halt or a breaker.
- Constants marked REVIEW here (tail count 10, $B$, $N$, horizons, attribution coverage) change only through the same change control as other REVIEW defaults (RISK_POLICY section 7).
- A live-eligible status stays derived from paper ledger rows only and never from a tail estimate (constitution clause 8).

## 10. Open questions

1. **Horizon.** Are 14 and 30 days the right horizons, or should the horizon follow the arm record's 168-hour expiry for anything that informs a live discussion?
2. **Ruin floor.** Is "below `min_trade_sol / max_trade_fraction`" the right meaning of ruin, or should the maintainer set a bankroll floor in the capital policy (ROADMAP 2.5)?
3. **Regimes.** What labels should split the history (launch volume, SOL volatility, venue changes), and where would they be recorded so they stay point-in-time?
4. **Replay as evidence.** Should replay-derived ES be shown next to paper ES, and if so with what label, given that replay never counts toward the paper window?
5. **Parametric tails.** Once enough data exists, should a peaks-over- threshold fit (generalised Pareto) be added as a labelled comparison for the 99 % level? It can extrapolate beyond the worst recorded loss, which historical ES cannot, but it adds model risk.
6. **Attribution sidecar.** Should strategy attribution move onto a hash-chained row, so tail contributions are as tamper-evident as the PnL they split? That would be an event-contract change under G-4.
7. **Currency.** Should a USD view be added, and from which price source with what licence?
8. **Reserve sizing.** How should ROADMAP 2.4's cash reserve use these numbers, given that most will read `insufficient data` for months?

## References

- Acerbi, C. and Tasche, D. (2002). "On the coherence of expected shortfall". *Journal of Banking and Finance* 26(7), 1487-1503. https://arxiv.org/abs/cond-mat/0104295
- Rockafellar, R. T. and Uryasev, S. (2002). "Conditional value-at-risk for general loss distributions". *Journal of Banking and Finance* 26(7), 1443-1471. https://doi.org/10.1016/S0378-4266(02)00271-6
- Basel Committee on Banking Supervision (2019). *Minimum capital requirements for market risk* (d457). https://www.bis.org/bcbs/publ/d457.htm
- Politis, D. N. and Romano, J. P. (1994). "The stationary bootstrap". *Journal of the American Statistical Association* 89(428), 1303-1313. https://doi.org/10.1080/01621459.1994.10476870
- Politis, D. N. and White, H. (2004). "Automatic block-length selection for the dependent bootstrap". *Econometric Reviews* 23(1), 53-70. https://doi.org/10.1081/ETC-120028836
- Patton, A., Politis, D. N. and White, H. (2009). "Correction to 'Automatic block-length selection for the dependent bootstrap'". *Econometric Reviews* 28(4), 372-375. https://doi.org/10.1080/07474930802459016
- Asmussen, S. and Albrecher, H. (2010). *Ruin Probabilities*, 2nd edition. World Scientific. https://doi.org/10.1142/7431
- Kupiec, P. (1995). "Techniques for verifying the accuracy of risk measurement models". *Journal of Derivatives* 3(2), 73-84. https://doi.org/10.3905/jod.1995.407942
- Christoffersen, P. (1998). "Evaluating interval forecasts". *International Economic Review* 39(4), 841-862. https://doi.org/10.2307/2527341
- Acerbi, C. and Székely, B. (2014). "Backtesting expected shortfall". *Risk*, December 2014. MSCI version: https://www.msci.com/documents/10199/22aa9922-f874-4060-b77a-0f0e267a489b
- McNeil, A. J. and Frey, R. (2000). "Estimation of tail-related risk measures for heteroscedastic financial time series: an extreme value approach". *Journal of Empirical Finance* 7(3-4), 271-300. https://doi.org/10.1016/S0927-5398(00)00012-8
- Fissler, T. and Ziegel, J. F. (2016). "Higher order elicitability and Osband's principle". *Annals of Statistics* 44(4), 1680-1707. https://doi.org/10.1214/16-AOS1439
- Bailey, D. H. and López de Prado, M. (2014). "The deflated Sharpe ratio: correcting for selection bias, backtest overfitting and non-normality". *Journal of Portfolio Management* 40(5), 94-107. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2460551
- Bailey, D. H., Borwein, J. M., López de Prado, M. and Zhu, Q. J. (2017). "The probability of backtest overfitting". *Journal of Computational Finance* 20(4), 39-69. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2326253
