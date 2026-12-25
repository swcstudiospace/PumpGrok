# Strategy leaderboard: specification

Status: Proposed spec for issue #267. Nothing here is built yet.

This page specifies the strategy leaderboard planned in
[ROADMAP.md](../ROADMAP.md), section 3. It says what each row shows,
where each number comes from in the desk today, how rows are ordered,
and what the desk does not yet record. It is a design for review, not a
feature, and it makes no claim about any strategy's results.

## 1. Purpose and non-goals

Purpose:

- Show which strategies rest on the strongest recorded, graded evidence,
  using the desk's own stages, grades, trial caps and divergence checks.
- Put the data window, sample size, trial count, drawdown and losses in
  front of the reader before anything else.
- Make weak or gamed evidence visible instead of hiding it.

Non-goals:

- **No headline-return ranking.** No row is sorted, coloured or badged by
  total return, Sharpe ratio, profit factor or any other gain measure.
- **No promotion of returns.** The ranked table carries no return
  column. Gains appear only on a strategy's detail view, beside its
  losses over the same window (section 6).
- **No financial advice.** A rank says how strong the evidence is, not
  that a strategy will make money or that anyone should follow it.
  `LIVE_ELIGIBLE` is a stage name, not a live trading record: in this
  release `pumpgrok run --mode live` exits 3.
- **No new gates.** The leaderboard reads the desk's existing rules. It
  never loosens a threshold and never moves a stage itself.
- **No fees.** Profit share (ROADMAP section 3.1) is under review and is
  out of scope.

## 2. The record each row is built from

One row is one strategy at one parameter set: the pair
(`strategy_id`, `params_hash`). The row is folded, read-only, from
these existing records:

| Record | Where it lives today | What the row takes from it |
|--------|---------------------|----------------------------|
| `PromotionStageSet` ledger rows | `src/pumpgrok/ledger/events.py`; folded by `current_stage()` and `last_stage_row()` in `src/pumpgrok/promotion/stages.py` | Stage, `params_hash`, `paper_window_start`, `evidence_hash`, `by`, `decision`, row timestamp |
| Decision log (`JournalNote` rows starting `PROMOTION transition `) | `decision_log()` in `promotion/stages.py`; demotions from `promotion/demotion.py` | Stage history, demotions and resets |
| Paper record | `paper_record()` / `paper_window()` in `promotion/stages.py`, returning `PaperRecord` from `promotion/thresholds.py` | `window_start`, `paper_days`, `closed_trades`, `gains_lamports`, `losses_lamports`, `max_drawdown_fraction` |
| Paper ledger rows | `PositionOpened`, `PositionClosed`, `MarkToMarket`, `FillRecorded` (source `paper`), attributed by ticket | Per-close `realized_pnl_lamports`, deployed `cost_basis_lamports` |
| Backtest report | `BacktestReport` in `src/pumpgrok/backtest/report.py` | `run_id`, `dataset_digest`, `data_start_utc`, `data_end_utc`, `window_start_utc`, `window_end_utc`, `elapsed_days`, `trade_count`, `max_drawdown`, `trial_count`, `holdout_id`, `promotion_reason` |
| Trial ledger | `TrialLedger` in `src/pumpgrok/backtest/trials.py`, at `var/backtest/RUNID/trials.jsonl` | Trial count per run, `eligible_for_promotion` |
| Evidence grade | `grade(DatasetMeta)` in `src/pumpgrok/backtest/grading.py`, via `grade_result()` in `backtest/scheduler.py` | `GradeResult.eligible` and `reasons` |
| Divergence verdict | `check()` in `src/pumpgrok/backtest/divergence.py`, stored in the promotion manifest by `record_promotion()` in `src/pumpgrok/upgrade/evidence.py` (`var/upgrade/promotions`) | `blocks_promotion`, `return_gap_pp`, `sharpe_gap`, `reasons` |
| Gate verdict | `evaluate_candidate()` in `src/pumpgrok/upgrade/gate.py` | `GateVerdict.reason` (`pass`, `out_of_bounds`, `too_many_trials`, `below_autonomy_level`, `holdout_failed`, `divergence_breach`) |
| Thresholds | `src/pumpgrok/config/promotion_thresholds.toml`, loaded by `load_thresholds()`; floors `MIN_PAPER_DAYS`, `MIN_CLOSED_TRADES`, `MIN_PROFIT_FACTOR`, `MAX_DRAWDOWN_FRACTION` in `src/pumpgrok/execution/live/live_gate.py` | The bars each row is measured against |

Nothing on the leaderboard is typed in by hand. Evidence a submitter
writes into a strategy submission issue
(`.github/ISSUE_TEMPLATE/strategy_submission.yml`, field `evidence`)
is never read into a row: it is unverified until the desk replays it.

## 3. Fields

"Shown" means on the ranked table. "Detail" means only on the
strategy's own page. "Hidden" means kept in the data file for audit but
not displayed. Section 10 lists the fields marked "gap".

| Field | Type | Source in the desk | How computed | Display |
|-------|------|--------------------|--------------|---------|
| `strategy_id` | string | `PromotionStageSet.strategy_id`; static registry `strategies/registry.py` | As recorded | Shown |
| `version_id` | string | Strategy version id (digest of source plus parameters, see `docs/strategies/README.md`) | As recorded; an identity, never a score | Detail |
| `params_hash` | string (64 hex) | `PromotionStageSet.params_hash` | As recorded | Shown (first 12 characters) |
| `stage` | enum `BACKTEST`, `PAPER`, `LIVE_ELIGIBLE` | `Stage` in `promotion/stages.py` | `current_stage()`; `BACKTEST` when no row exists. `LIVE` is never stored and never shown | Shown |
| `stage_since_utc` | UTC timestamp | Latest `PromotionStageSet` row `ts_utc` | As recorded | Detail |
| `evidence_grade` | enum `graded`, `not_graded` | `grade()` in `backtest/grading.py` | `graded` only when `GradeResult.eligible` is true: data kind `recorded`, complete, at least `LONG_MIN_DAYS` (30.0) days, at most `GAP_LIGHT_MAX` (2) gaps | Shown |
| `grade_reasons` | list of strings | `GradeResult.reasons` | As returned ("pass" or each failing condition) | Detail |
| `backtest_window` | start and end UTC, days | `BacktestReport.window_start_utc`, `window_end_utc`, `elapsed_days` | As recorded | Shown |
| `backtest_trade_count` | integer | `BacktestReport.trade_count` (`MetricsReport.trade_count`) | Fills summarized, not round trips | Detail |
| `paper_window` | start UTC, days | `PaperRecord.window_start`, `PaperRecord.paper_days` | First attributed `PositionOpened` to the read time | Shown |
| `closed_trades` | integer | `PaperRecord.closed_trades` | Count of attributed `PositionClosed` rows | Shown (the sample size) |
| `trial_count` | integer | `BacktestReport.trial_count`, `HarnessResult.trial_count`, manifest `trial_count` | Trials in the run that produced the evidence; gap: not summed across runs | Shown, with the cap "of 20" |
| `max_drawdown_paper` | fraction 0 to 1 | `PaperRecord.max_drawdown_fraction` | `(peak - equity) / peak` over marked equity, peak starting at deployed cost basis (`_record()` in `promotion/stages.py`) | Shown |
| `max_drawdown_backtest` | fraction 0 to 1 | `BacktestReport.max_drawdown` | As recorded | Detail |
| `losing_trade_share` | fraction 0 to 1 | Gap: not stored; derivable from the per-close P&L folded in `_fold_strategy()` | Closes with `realized_pnl_lamports < 0` divided by `closed_trades` | Shown |
| `worst_loss` | lamports and fraction of deployed capital | Gap: not stored; derivable as above | Most negative `realized_pnl_lamports` over the window; fraction uses the deployed cost basis of the fold | Shown |
| `losses_lamports` | integer | `PaperRecord.losses_lamports` | Sum of losing realized P&L as a positive magnitude | Detail |
| `gains_lamports` | integer | `PaperRecord.gains_lamports` | Sum of winning realized P&L | Detail, only beside `losses_lamports` |
| `meets_profit_factor_floor` | boolean | `evaluate_paper_record()` in `promotion/thresholds.py` | Gains over losses compared with `min_profit_factor` (1.20); the ratio itself is not shown | Detail |
| `paper_thresholds_met` | boolean plus reason | `evaluate_paper_record()` | Its verdict and one-line reason | Shown as yes or no |
| `divergence_return_gap_pp` | number | `DivergenceVerdict.return_gap_pp` | Absolute backtest-minus-paper return gap in percentage points, same window | Shown as a gap against its 2.0 limit, never as a return |
| `divergence_sharpe_gap` | number | `DivergenceVerdict.sharpe_gap` | Absolute Sharpe-style gap, same window | Shown against its 0.5 limit |
| `divergence_blocks` | boolean | `DivergenceVerdict.blocks_promotion` | True when either gap is at or past its limit | Shown |
| `holdout_passed` | boolean | `HarnessResult.holdout_net_lamports` | True when the once-only holdout net is above zero (the gate's `holdout_failed` rule); the net itself is not shown | Detail |
| `gate_reason` | enum (`GateReason`) | `GateVerdict.reason` | As recorded | Detail |
| `evidence_hash` | string | `PromotionStageSet.evidence_hash` | As recorded | Hidden (audit) |
| `run_id`, `dataset_digest`, `holdout_id` | strings | `BacktestReport` | As recorded | Hidden (audit) |
| `demotions` | list | `decision_log()`; `detect_demotion()`, `reset_on_hash_change()` in `promotion/demotion.py` | Every move down, with its trigger | Detail |
| `listing_status` | enum `ranked`, `accumulating`, `backtest_only`, `flagged` | This spec, section 4.2 | Rules in section 4.2 | Shown |
| `last_updated_utc` | UTC timestamp | Newest ledger row read for this row | Max `ts_utc` over the rows folded | Shown |

## 4. Ranking rules

### 4.1 Sort keys, in order

Only rows with `listing_status = ranked` get a rank number. Within
them, sort by:

1. `stage`, highest first: `LIVE_ELIGIBLE`, then `PAPER`.
2. `paper_thresholds_met`, true first.
3. `paper_days`, most first (longer recorded paper evidence).
4. `closed_trades`, most first (larger sample).
5. `trial_count`, fewest first (less selection from many tries).
6. `max_drawdown_paper`, smallest first.
7. Divergence, smallest first, measured as the larger of
   `return_gap_pp / 2.0` and `sharpe_gap / 0.5` (each gap as a share of
   its own D7 limit from `backtest/divergence.py`).

Tie-breaks, in order: earliest `paper_window_start`, then `strategy_id`
in plain byte order, so the same records always give the same order.

No key reads a gain. Drawdown and divergence order rows only after the
amount of evidence; they say how much the record disagrees with itself
or fell, not how much it earned.

### 4.2 Who is ranked, and who is listed without a rank

A row is listed but **not ranked** when any of these hold. The row shows
every reason that applies.

| Status | Rule | Desk source |
|--------|------|-------------|
| `backtest_only` | `stage` is `BACKTEST` | `current_stage()` |
| `accumulating` | `paper_days` below `min_paper_days` (14) or `closed_trades` below `min_closed_trades` (50) | `promotion_thresholds.toml` |
| `flagged` | `evidence_grade` is `not_graded` | `grade()` |
| `flagged` | `trial_count` above `MAX_ELIGIBLE_TRIALS` (20) | `backtest/trials.py` |
| `flagged` | `divergence_blocks` is true | `check()` |
| `flagged` | Zero-loss paper record: `closed_trades > 0` and `losses_lamports == 0` (the desk refuses it: "profit factor undefined") | `advance_stage()`, `evaluate_paper_record()` |
| `flagged` | `max_drawdown_paper` above `max_drawdown_fraction` (0.15) | `promotion_thresholds.toml` |
| `flagged` | Any record fails to verify (section 7) | This spec |

A run above `MAX_ALLOWED_TRIALS` (50) never appears: the trial ledger
refuses to store it (`TooManyTrialsError`).

### 4.3 Demotion and reset

The leaderboard follows the desk and never demotes on its own:

- `detect_demotion()` moves a strategy back one stage when evidence no
  longer meets thresholds, a kill row is present or a halt is present.
- `pumpgrok promotion demote --strategy ID` (`demote_one_stage()`)
  moves it back one stage by hand.
- A new active parameter set resets it to `BACKTEST`
  (`reset_on_hash_change()`; `PromotionStageSet` docstring). Because a
  row is keyed by `params_hash`, the new set starts as a new row with no
  evidence. The old row stays in history, marked "superseded", unranked.

A demoted row shows the demotion, its trigger and its date on the
detail view for at least 90 days (proposed; see section 11).

## 5. Multiple testing

Ranking many strategies and picking the top one is itself a search, so
the board must not hide how much searching happened.

What the desk already does (Built):

- The trial ledger counts variants per run; results past 20 trials are
  ineligible and past 50 are refused (`backtest/trials.py`).
- The holdout is evaluated once for the search winner, and the gate
  refuses a candidate whose hash is not the winner
  (`evaluate_candidate()` in `upgrade/gate.py`).
- Only graded evidence (recorded, complete, at least 30 days, at most 2
  gaps) counts, and data stamped after a decision cannot change it.

What the leaderboard adds:

- `trial_count` is shown on every row as "N of 20".
- The header states how many strategies and parameter sets are listed in
  total, ranked or not, so readers can see the size of the field.
- The board never sorts by Sharpe or return, which removes the main
  reward for overfitting.

What is not done and is listed as a gap: a selection-adjusted measure.
The literature gives two standard tools. The deflated Sharpe ratio
adjusts a Sharpe ratio for the number of trials and for non-normal
returns (Bailey and Lopez de Prado,
<https://papers.ssrn.com/abstract=2460551>). The probability of
backtest overfitting estimates how often the in-sample winner falls
below the median out of sample (Bailey, Borwein, Lopez de Prado and Zhu,
<https://papers.ssrn.com/abstract=2326253>). Harvey and Liu discuss
haircutting reported Sharpe ratios for multiple testing
(<https://people.duke.edu/~charvey/Research/Published_Papers/P120_Backtesting.PDF>).
Either could later be shown as a warning flag, never as a sort key that
rewards a high adjusted return. Both need cumulative trial counts the
desk does not keep today.

## 6. Display rules

- **Every number carries its window and sample size.** A drawdown reads
  "0.08 over 21 paper days, 64 closed trades", not "0.08".
- **Losses beside gains.** `gains_lamports` appears only on the detail
  view and only next to `losses_lamports`, `losing_trade_share` and
  `worst_loss` for the same window, in the same font size.
- **No return colours or badges.** No green or red for gains, no
  "top performer", no arrows for return.
- **Stages explained.** A note under the table says `LIVE_ELIGIBLE`
  means the paper record met the thresholds; it is not live trading.
- **Times in UTC**, as the desk records them.
- **Unranked rows are visible**, below the ranked table, grouped by
  status with their reasons.
- **Fixed disclaimer**, shown above the table and on every detail page,
  word for word:

  > This leaderboard ranks strategies by the strength of their recorded
  > paper and replay evidence, not by returns. It is not financial
  > advice and not a recommendation to trade. Paper and replay results
  > use recorded or simulated fills; live slippage, latency and partial
  > fills are worse. Memecoins can lose all their value quickly. Past
  > results say nothing reliable about future markets.

## 7. Anti-gaming rules

1. **Ledger only.** Every field comes from ledger rows, the trial
   ledger, backtest reports and promotion manifests. No hand-entered
   numbers.
2. **Verified before shown.** A row is built only when its replay hash
   matches, the paper ledger's hash chain verifies (as in
   `cli/backtest_paper_gate.py`) and the manifest does not conflict
   (`PromotionEvidenceConflict`). A failure flags the row.
3. **Writers only.** Stage rows count only when `by` is a `human:` or
   `gate:` writer (`stage_rows()` filter).
4. **New parameters, new row.** A changed `params_hash` starts with no
   evidence; old evidence does not carry over.
5. **Trials cannot be reset by renaming a run.** Trial counts must add
   up across every run id for the same strategy and parameter family
   (gap: section 10).
6. **Duplicates collapse.** Two rows with the same `version_id` and
   `params_hash` under different names show as one, credited to the
   earliest submitter (gap).
7. **History is never deleted.** Demotions, resets and flags stay on the
   detail view; withdrawing a strategy marks it withdrawn.
8. **Manipulation boundary.** A strategy found trading on anything but
   observed public signals, or coordinating buys, wash trading or
   generating volume ([CONTRIBUTING.md](../../CONTRIBUTING.md)), is
   removed from ranking and marked.
9. **Self-reported evidence is never ranked** (section 2).

## 8. Example table

Every row below is a **fictional placeholder** to show layout. None is
a real strategy or a real result.

| Rank | Strategy (EXAMPLE) | Stage | Grade | Paper window | Closed trades | Trials | Max drawdown | Losing share | Worst loss | Divergence (return / Sharpe) | Updated (UTC) |
|------|--------------------|-------|-------|--------------|---------------|--------|--------------|--------------|------------|------------------------------|---------------|
| 1 | example-alpha | LIVE_ELIGIBLE | graded | 30 days from 2027-01-01 | 72 | 6 of 20 | 0.09 | 0.46 | 0.011 of deployed | 0.7 pp / 0.12 | 2027-01-31 |
| 2 | example-beta | PAPER | graded | 18 days from 2027-01-13 | 55 | 14 of 20 | 0.12 | 0.51 | 0.018 of deployed | 1.4 pp / 0.31 | 2027-01-31 |
| - | example-gamma | PAPER (accumulating) | graded | 6 days from 2027-01-25 | 19 | 3 of 20 | 0.04 | 0.42 | 0.007 of deployed | not compared | 2027-01-31 |
| - | example-delta | PAPER (flagged: 23 trials over the 20 cap) | graded | 25 days from 2027-01-06 | 61 | 23 of 20 | 0.10 | 0.48 | 0.015 of deployed | 0.9 pp / 0.20 | 2027-01-31 |

## 9. Data format (JSON schema sketch)

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "PumpDesk leaderboard row (proposed)",
  "type": "object",
  "required": ["strategy_id", "params_hash", "stage", "evidence_grade",
               "paper_window", "closed_trades", "trial_count",
               "max_drawdown_paper", "listing_status", "last_updated_utc"],
  "properties": {
    "strategy_id": {"type": "string"},
    "version_id": {"type": "string"},
    "params_hash": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
    "stage": {"enum": ["BACKTEST", "PAPER", "LIVE_ELIGIBLE"]},
    "evidence_grade": {"enum": ["graded", "not_graded"]},
    "grade_reasons": {"type": "array", "items": {"type": "string"}},
    "backtest_window": {"type": "object", "properties": {
      "start_utc": {"type": "string"}, "end_utc": {"type": "string"},
      "days": {"type": "number", "minimum": 0}}},
    "paper_window": {"type": "object", "properties": {
      "start_utc": {"type": "string"},
      "days": {"type": "integer", "minimum": 0}}},
    "closed_trades": {"type": "integer", "minimum": 0},
    "trial_count": {"type": "integer", "minimum": 1, "maximum": 50},
    "max_drawdown_paper": {"type": "number", "minimum": 0, "maximum": 1},
    "losing_trade_share": {"type": ["number", "null"], "minimum": 0, "maximum": 1},
    "worst_loss": {"type": ["object", "null"], "properties": {
      "lamports": {"type": "integer", "maximum": 0},
      "fraction_of_deployed": {"type": "number", "minimum": 0}}},
    "paper_thresholds_met": {"type": "boolean"},
    "divergence": {"type": ["object", "null"], "properties": {
      "return_gap_pp": {"type": "number", "minimum": 0},
      "sharpe_gap": {"type": "number", "minimum": 0},
      "blocks_promotion": {"type": "boolean"},
      "reasons": {"type": "array", "items": {"type": "string"}}}},
    "listing_status": {"enum": ["ranked", "accumulating", "backtest_only", "flagged"]},
    "status_reasons": {"type": "array", "items": {"type": "string"}},
    "rank": {"type": ["integer", "null"], "minimum": 1},
    "evidence_hash": {"type": "string"},
    "last_updated_utc": {"type": "string"}
  },
  "additionalProperties": false
}
```

The schema has no field for total return, Sharpe ratio or profit factor
on purpose. `gains_lamports` and `losses_lamports` belong to the detail
view's own record, which always carries both.

## 10. Gaps between this spec and what the desk records today

1. **Losing-trade share and worst loss are not stored.** `PaperRecord`
   keeps only sums of gains and losses. The per-close P&L exists inside
   `_fold_strategy()` but is not returned or persisted.
2. **Trial count is per run, not per strategy.** `TrialLedger` lives at
   `var/backtest/RUNID/trials.jsonl`; a new run id starts from zero.
3. **The grade is not stored with the stage.** `PromotionStageSet`
   keeps `evidence_hash`, not the `GradeResult` or the `DatasetMeta`
   that produced it.
4. **No per-strategy divergence history.** Divergence is stored per
   candidate in the promotion manifest, not per strategy over time.
5. **Two stage records.** `current_stage()` reads `PromotionStageSet`
   rows, while `demote_one_stage()` and `reset_on_hash_change()` write
   `JournalNote` rows starting `PROMOTION stage=` and read them with
   `read_stage_row()`. The leaderboard needs one agreed source.
6. **No duplicate detection** across strategy names with the same
   `version_id` and `params_hash`.
7. **No selection-adjusted statistic** (deflated Sharpe ratio or
   probability of backtest overfitting).
8. **No published read model or export.** `var/health.json` carries
   `stages` and `recent` only; there is no per-strategy evidence file a
   public board could read.
9. **No staleness rule.** Nothing marks a paper record that stopped
   updating.

## 11. Open questions

1. Which stage record is authoritative (gap 5)?
2. Should `gains_lamports` appear at all, even on the detail view?
3. How stale may a row get before it is unranked (7 days proposed)?
4. How long should a demotion stay visible (90 days proposed)?
5. Should trial counts be summed per `strategy_id` or per declared
   parameter family in `upgrade_space.toml`?
6. `PaperRecord`'s docstring describes drawdown over cumulative realized
   P&L, while `_record()` computes it over marked equity. Which wording
   is right?
7. Should strategies loaded by followers (ROADMAP section 3, "Follow")
   publish their own rows, and how would those records be verified?
