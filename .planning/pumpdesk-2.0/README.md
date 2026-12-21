# PumpDesk 2.0 upgrade plan (proposed, not adopted)

Status: PROPOSED. Written 2026-12-21 at the owner's request as a plan only.
Nothing here is built, scheduled or promised. It becomes a GSD milestone only
when the owner adopts it (for example through `/gsd-new-milestone`, which would
copy the phases below into `.planning/ROADMAP.md` and `.planning/REQUIREMENTS.md`
and give them final phase numbers).

Owner: bot-00-chief (this planning tree). Every later code phase lands through
the owning seats per `ownership.yaml` and `docs/cross-bot-protocol.md`.

## What 2.0 is

PumpDesk 2.0 rebuilds the desk as a multi-language system so that the parts
that decide and price trades run as fast and as provably as possible, while
the parts that supervise, talk and remember run on a platform built to stay up:

| Layer | Today (0.1.0, Python) | 2.0 target |
|---|---|---|
| Build | `uv` + `make` | Bazel (bzlmod) across Python, Rust, Rattle and Elixir; `make` kept as a thin wrapper |
| Trading core (curve math, fees, risk checks, ledger fold) | Python, integer lamports, `Decimal` ratios | Rattle, with `requires`/`ensures` contracts, differential-tested against the Python core |
| Host and supervision | asyncio supervisor, ten seats | Elixir/OTP with Phoenix: supervision trees, the event bus, HTTP, health, metrics and a live dashboard |
| Core binding | in-process Python calls | Port to a proved Rattle executable by default; NIF (Rust SDK, Rustler) as an opt-in fast path |
| Durable work | cron, sqlite sidecars | Temporal workflows on the Temporal Rust SDK (recording, backtests, promotion, arm expiry, settlement) |
| Bot access | plugins and CLI | One versioned agent API used by Muse (tool calls) and Dots (chat commands), plus a read-only Discord surface |
| Actuarial hedging | not built (docs/ROADMAP.md section 2) | exposure model, dependency graph, market, on-chain and news feeds, hedge candidates in paper |
| HFT | not built | optional module: user-deployed RPC and co-located signer, sub-10 ms RPC round trip target, paper and shadow first |
| Strategy-leader profit share | Under review (docs/ROADMAP.md 3.1) | design and terms only, built only after legal advice and a human-approved policy amendment |

## What does not change

- The security constitution (`rules/pumpgrok-team.mdc`) and the manipulation
  boundary (`docs/RISK_POLICY.md` section 4) bind every phase. Where a 2.0
  feature needs a change to either (HFT throughput, the follow and profit-share
  programme), the change goes through the existing amendment process: drafted
  for the owner, applied only by a human-approved pull request.
- Live trading stays off by default. `run --mode live` keeps exiting 3 until
  the nine live preconditions hold and a human creates an arm record.
- Replay determinism is the migration oracle: the smoke-10m and trading-smoke
  hashes must come out byte-identical when any component is ported.
- Reports carry no return claims (clause 8). Speed targets in this plan are
  engineering measurements, not trading outcomes.

## Files

| File | Contents |
|---|---|
| [RESEARCH.md](RESEARCH.md) | Verified facts the plan rests on (Rattle, Temporal, Bazel, BEAM), with sources and dates |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Target architecture, the NIF versus Port decision, latency budget |
| [ROADMAP.md](ROADMAP.md) | Phases 2.0-P0 to 2.0-P9 with goals, dependencies, exit criteria and go/no-go gates |
| [REQUIREMENTS.md](REQUIREMENTS.md) | Requirement ids with measurable acceptance targets |
| [RISKS.md](RISKS.md) | Risk register, HFT manipulation limits, profit-share legal gates, open questions for the owner |

## Relation to open work

- PumpMuse v5 is the open milestone (`.planning/STATE.md`,
  `.planning/milestones/v5-MILESTONE-AUDIT.md`): the 4-week paper run (to about
  2026-12-30), the backtest loop and the live-path remainder. 2.0 does not
  touch the running paper desk. Phases 2.0-P0 to 2.0-P2 in ROADMAP.md are research, build and
  spike work that can run beside v5; 2.0-P3 onward starts after v5 closes,
  unless the owner decides otherwise (RISKS.md, question Q1).
- The public roadmap (`docs/ROADMAP.md`) stays the outward-facing statement.
  This plan is the internal engineering view of its Planned and Under review
  items plus the platform rewrite.
