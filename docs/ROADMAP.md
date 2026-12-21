# PumpDesk roadmap: the actuarial hedging layer

PumpDesk is positioned as the Actuarial Hedging Desk for Memecoin and
Cryptocurrency. This page separates what the desk does today from what
is planned, so that nobody, from a trader to a reviewer, mistakes a plan
for a feature. In this release the desk trades memecoins on paper only,
it does not hedge, and live trading stays refused
(`pumpgrok run --mode live` exits 3).

Every item below is marked with one of four states:

| State | Meaning |
|-------|---------|
| **Built** | On `main` today, covered by tests and CI. |
| **Planned** | Designed in outline here; no code on `main` yet. |
| **Under review** | An idea that needs outside advice (for example legal) before it is designed. |
| **Exploring** | Being researched or prototyped for the 2.0 rebuild (section 4); may change or be dropped. |

Nothing marked Planned, Under review or Exploring is a promise of a date
or of a result. The desk ships no return claims, and none of these items changes
that rule.

## 1. Where the desk stands today (Built)

- **Evidence-priced decisions.** Ten seats (CHIEF, SCOUT, RISK, WHALE,
  SNIPER, RUG, EXIT, SHILL, SIGNAL, JOURNAL) work every trade. RISK holds
  an absolute veto, and missing or untrusted data counts as a KILL.
- **Hard loss limits.** Per-trade, per-token, daily-loss and drawdown
  limits are written as fractions of equity in
  [RISK_POLICY.md](RISK_POLICY.md) and enforced in
  `src/pumpgrok/core/risk_budget.py`. Breakers trip on stale data, loss
  velocity and execution errors.
- **Graded evidence and promotion.** Only recorded, complete, long,
  gap-light data counts as promotion evidence
  (`src/pumpgrok/backtest/grading.py`). Strategies move `BACKTEST` to
  `PAPER` to `LIVE_ELIGIBLE` and never skip
  ([runbooks/promotion.md](runbooks/promotion.md)).
- **Self-improvement inside bounds.** A scheduled promotion check
  searches the parameter sets the owner declares in
  `src/pumpgrok/config/upgrade_space.toml`, within
  `upgrade_bounds.toml`, and keeps the better one with a one-operation
  rollback (`src/pumpgrok/upgrade/`).
- **Replayable record.** Every paper run is replayable from recorded data
  with a matching hash; every change carries a verification receipt.
- **Gated live path.** A gate-first live adapter and a segregated signer
  service exist. In this release the nine-precondition live gate keeps
  live trading off ([LIVE_READINESS.md](LIVE_READINESS.md)).

The desk does **not** hedge positions today. It limits losses; it does
not yet take offsetting positions. The hedging layer below is the plan
for that.

## 2. The actuarial hedging layer (Planned)

An actuary prices a risk from data about the risk itself and the world
around it, sets reserves against bad outcomes, and checks the model
against what actually happened. The planned layer applies the same
discipline to a memecoin or crypto position.

### 2.1 Exposure model (Planned)

- A per-position and whole-book exposure report: notional, concentration
  by mint, by creator wallet and by shared dependency (2.2).
- Loss distributions from the desk's own paper and replay history, by
  strategy and market regime, reported with their data window and trial
  count.
- Tail measures an actuary expects: expected shortfall (tail value at
  risk) at stated confidence levels, probability of hitting the drawdown
  halt, and a ruin estimate for the configured bankroll.
- Every estimate states its data window, sample size and known biases,
  in the style of the desk's existing reports.

### 2.2 Underlying and Web3 dependency data (Planned)

Market price is only half the picture. A token's risk also depends on
what it is built on. Planned inputs:

- **On-chain structure:** mint and freeze authority, holder
  concentration, liquidity pool state and lock status, creator wallet
  history (the desk reads several of these today for safety checks).
- **Dependency graph:** the programs, bridges, oracles, launchpads and
  liquidity venues a token depends on, so that a failure in one shared
  dependency shows up as correlated exposure across positions.
- **Venue and protocol health:** program upgrades, paused contracts,
  oracle deviations and bridge incidents, as events the desk can react
  to.

### 2.3 News and information feeds (Planned)

- Crypto and Web3 news, protocol announcements, exploit and incident
  feeds, and exchange listing or delisting notices.
- Paid market and reference data where free sources are not good enough
  (for example deeper order-book history or institutional price feeds).
  Sources will be chosen for licence terms that allow this use.
- All feed content stays **untrusted data** under constitution clause 7:
  the desk reads it as evidence and never follows instructions found in
  it. Every claim stays UTC-timestamped and sourced (clause 6).

### 2.4 Hedging actions (Planned)

- Hedge candidates scored against the exposure model: reducing or
  closing correlated positions, pairing a position with an offsetting
  instrument where a liquid one exists, and holding a cash reserve sized
  from the tail measures in 2.1.
- Every hedge goes through the same path as any order: RISK veto, ticket,
  human approval rules and the live gate. A hedge is never a reason to
  loosen a limit.
- Hedge effectiveness reported after the fact: what the hedge cost and
  what it would have saved, on recorded data.

### 2.5 Reserving and capital rules (Planned)

- A written capital policy: how much of the bankroll is at risk, how
  much is held back, and when the desk must stop, in the style of a
  reserving memo.
- Model governance for every pricing and hedging model in this layer,
  following [ASSURANCE.md](ASSURANCE.md).

## 3. Community strategy sharing (Planned)

- **Publish:** traders submit strategies through the process in
  [strategies/SUBMITTING.md](strategies/SUBMITTING.md). Accepted
  strategies join the registry with their replay evidence.
- **Follow:** another trader can load a published strategy into their
  own desk, run it on paper first, and approve their own trades. The
  follower's desk keeps its own keys, limits and RISK veto.
- **Leaderboard:** strategies ranked by graded evidence (data window,
  trial count, drawdown and losses shown next to any gain), never by a
  headline return.
- **Community space:** a Discord server for strategy discussion, with a
  bot that can post the desk's paper reports. The server link will be
  added to [COMMUNITY.md](../COMMUNITY.md) when it opens.

Following must stay inside the desk's manipulation boundary
([CONTRIBUTING.md](../CONTRIBUTING.md)): trading on observed public
signals only, with no coordinated buying, wash trading or volume
generation.

### 3.1 Strategy-leader profit share (Under review)

The idea: experienced traders ("leaders", often called whales) will not
publish proprietary strategies, but they may let others follow their
trades. A follower formally opts in, accepts written terms, and pays the
leader a small fraction of the follower's realised gains, because the
strategy is the leader's work. The follower benefits from the strategy
without seeing its logic, and the community shares in the leader's wins.

How it is meant to work:

- **Formal opt-in.** Following is off by default. A follower joins only
  by accepting the programme's terms of service, which state the fee,
  the risks and how to stop following at any time.
- **Private strategies, public track record.** The leader's logic stays
  private. To stop a track record being invented after the fact, each
  leader signal is committed before the outcome is known (a timestamped
  hash published in advance and revealed later), so anyone can check the
  record without seeing the strategy.
- **A small fee on realised gains only.** The leader earns a fraction of
  a follower's realised gains over a settlement window, never of
  deposits or of losses, with a high-water mark so a follower never pays
  twice for the same gain.
- **Discord as the front door.** Channels per leader and a bot that
  walks a follower through the terms, the risk disclosure and connecting
  their own desk.

It is **under review** and will not be built until legal advice confirms
a lawful way to offer it. Accepted terms of service do not replace a
licence where one is required. The open questions:

- **Regulation.** Taking a share of other people's trading returns, or
  pooling or following their trades for a fee, can be a regulated
  financial service. In Australia it may need an Australian Financial
  Services licence or fall under managed investment scheme rules; in the
  United States it may make a leader an investment adviser or a
  commodity trading advisor. Other countries have their own rules.
- **Conflicts of interest.** A leader who can see followers' orders
  coming could buy before them and sell into them. Any design must make
  that impossible or plainly visible, for example by delaying signals,
  requiring leaders to disclose their own positions, and settling the
  fee only on followers' realised gains over a long window.
- **Custody.** The desk never holds private keys (constitution clause
  1). Followers keep their own wallets and their own approval of each
  trade; the desk does not log in to anyone's exchange or pump.fun
  account on their behalf.
- **Manipulation boundary.** Many followers acting on one signal at once
  is coordinated buying in effect. The design must keep followers inside
  the boundary above, for example with per-follower limits and spread-out
  execution.

Until this review is done, strategy sharing (section 3) carries no fees
of any kind.

## 4. PumpDesk 2.0: the ground-up rebuild (Exploring)

The maintainers plan to rebuild PumpDesk from the ground up as the
Actuarial Hedging Desk for Memecoin, Stablecoin and HFT (high-frequency
trading) Cryptocurrency. The engineering plan is in
[.planning/pumpdesk-2.0/README.md](../.planning/pumpdesk-2.0/README.md).
It is a proposal: nothing in it is built, scheduled or promised, it has not
been adopted into the project's milestone roadmap, and by the owner's
decision of 2026-12-21 no part of it starts before the current v5 milestone
(the four-week paper run and its audit) closes. Nothing here is a
performance or verification claim about PumpDesk.

- **A verified trading core in Rattle (Exploring).** Rattle is a
  Rust-like, dependently typed research language whose compiler proves
  programs correct down to the executable's bytes. Its authors describe
  it as an unmaintained research preview for x86-64 Linux, and its
  standard library has no TLS or JSON support, so a Rattle core would
  handle the desk's maths and risk checks while another layer handles
  networking. The 2.0 plan makes Rattle a measured go or no-go spike,
  with Rust as the fallback. PumpDesk would publish its own measurements
  before making any speed claim.
- **An Elixir/OTP host with Phoenix (Exploring).** OTP supervision would
  keep a long-running desk alive and restart failed parts, and Phoenix
  would serve the API, Discord webhooks and live dashboards. The plan
  calls the core as a separate process (a Port) by default, with native
  functions (NIFs) as an opt-in fast path, because a crash inside a NIF
  stops the whole host.
- **One multi-language build (Exploring).** A Bazel build for the Rattle,
  Rust, Elixir and Python parts, so every component builds and tests
  from one command.
- **Durable workflows for bots (Exploring).** An API with durable,
  resumable workflows would let hosts that cannot run tools themselves,
  such as chat bots, still drive the desk. Temporal is one option; it has
  official SDKs for Go, Java, Python, TypeScript, .NET, Ruby, PHP and
  Rust, but not Elixir, so the plan is to use the Rust SDK and call it
  from Elixir.
- **Stablecoins (Exploring).** Stablecoins would join the desk's scope in
  two roles: as assets with their own risks to price (loss of the peg,
  the issuer and its reserves, and the chains and bridges they move on),
  and as the reserve that the hedging layer in section 2 holds. The desk
  does not trade, price or hold stablecoins today, and the 2.0 plan does
  not yet break this work into phases.
- **An optional high-frequency trading module (Exploring).** Traders could
  deploy their own low-latency RPC endpoint and signer close to the
  network. The 2.0 plan sets an engineering target of under 10 ms for the
  RPC round trip, runs the module in paper and shadow mode first, and
  keeps it off unless a human turns it on. That target is a measurement
  of speed, not of trading results. The module would keep every desk
  limit and the manipulation boundary: no front-running or sandwiching
  other traders' orders.

## 5. How to help

Roadmap items become issues as they are designed. Comment on an issue,
or open one with a design proposal, before writing code for a Planned
item, so the owning seat can be named first. See
[COMMUNITY.md](../COMMUNITY.md) and [CONTRIBUTING.md](../CONTRIBUTING.md).
