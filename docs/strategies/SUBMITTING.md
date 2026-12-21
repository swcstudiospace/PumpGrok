# Submitting a trading strategy

Anyone can propose a strategy for the PumpDesk registry, coded or not.
This guide explains the two routes, what evidence a strategy needs, and
how it is reviewed. Read the strategy format in [README.md](README.md)
first.

A submitted strategy is research, not advice. It runs on paper first in
every desk that loads it, and every trader approves their own trades.

## Route 1: describe it (no code needed)

Open a **Strategy submission** issue
(<https://github.com/swcstudiospace/PumpDesk/issues/new/choose>) and fill
in:

1. **The signal in plain words.** What must be true on the tape or
   on-chain for the strategy to want a buy, and what makes it sell.
2. **Parameters and their sensible ranges.** For example "window 10 to
   120 seconds". The desk only accepts whole-number parameters with
   declared bounds.
3. **Why it should work.** The market behaviour you think it captures.
4. **How it fails.** The conditions where you expect it to lose. A
   submission without this section is not reviewed.
5. **Any evidence you have.** Data window, number of trades, wins and
   losses, worst drawdown. Never paste a wallet address you don't want
   public, and never paste keys.

A maintainer or contributor turns an accepted description into code and
credits you as the author.

## Route 2: code it

1. Add a class in `src/pumpgrok/strategies/` that follows the format in
   [README.md](README.md): registered in the static registry, reads only
   the read-only `Tape`, returns `Intent` objects, and declares bounded
   integer parameters in `base.py` and `upgrade_bounds.toml`.
2. Add tests beside the existing ones in `tests/strategies/`.
3. Replay it on the bundled datasets and record each run: dataset,
   strategy version id, parameters and result (see "Evaluating a
   strategy" in [README.md](README.md)).
4. Add a worked example page in `docs/strategies/` like
   [trade-flow-imbalance.md](trade-flow-imbalance.md).
5. Open a pull request following [CONTRIBUTING.md](../../CONTRIBUTING.md),
   with your replay runs in the description.

## What every submission must show

| Evidence | Why |
|----------|-----|
| Data window and number of trades | A result on a handful of trades is noise |
| Trial count (how many variants you tried) | More than 20 trials makes a result ineligible for promotion |
| Losses and worst drawdown next to any gain | A gain without its losses can't be judged |
| How it fails | So followers know when to switch it off |

## How a strategy is reviewed

1. **Safety review.** RISK checks that the strategy stays inside the
   desk's limits and the manipulation boundary: observed public signals
   only, no coordinated buying, wash trading or volume generation.
2. **Replay review.** The strategy is compared with the baselines on the
   same datasets, one change at a time.
3. **Registry.** An accepted strategy joins the registry at the
   `BACKTEST` stage. It reaches `PAPER` and `LIVE_ELIGIBLE` only on
   graded evidence ([runbooks/promotion.md](../runbooks/promotion.md)).

Rejected submissions get a written reason, and you can resubmit.

## Following a published strategy

Planned: a leaderboard ranked by graded evidence and a way to load a
published strategy into your own desk. See
[ROADMAP.md](../ROADMAP.md), section 3. Profit sharing between strategy
leaders and followers is under legal review and carries no fees today.
