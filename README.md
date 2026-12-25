# PumpDesk

**The Actuarial Hedging Desk for Memecoin and Cryptocurrency.**

![PumpDesk, the Actuarial Hedging Desk for Memecoin and Cryptocurrency](banner.jpg)

[![GitHub stars](https://img.shields.io/github/stars/swcstudiospace/PumpDesk)](https://github.com/swcstudiospace/PumpDesk/stargazers)
[![GitHub forks](https://img.shields.io/github/forks/swcstudiospace/PumpDesk)](https://github.com/swcstudiospace/PumpDesk/network/members)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue)](LICENSE)
[![CI](https://github.com/swcstudiospace/PumpDesk/actions/workflows/ci.yml/badge.svg)](https://github.com/swcstudiospace/PumpDesk/actions/workflows/ci.yml)

Languages: **English** | [Português (Brasil)](docs/i18n/README.pt-BR.md)

PumpDesk is a self-learning, self-improving trading desk for Solana memecoins and crypto, run by AI agents. Ten specialist seats (CHIEF, SCOUT, RISK, WHALE, SNIPER, RUG, EXIT, SHILL, SIGNAL, JOURNAL) scout, size, veto, enter, exit and journal every trade. The desk prices each decision against its own recorded evidence and hard loss limits, the way an actuary prices risk, and it learns: strategies earn their way from backtest to paper trading to live eligibility only on graded results, and a scheduled check re-tests declared parameter sets and promotes the better one, with rollback.

It is built for traders, not only for programmers. You don't need to drive a command line: ask the agent you already use (Muse, Dot, Claude Code, Cursor, Grok) to clone PumpDesk onto your machine and stand up the desk, then talk to it like a trading floor.

Version 0.1.0, the package version (see `pyproject.toml`). The project was formerly named PumpGrok; see [docs/RENAME.md](docs/RENAME.md) for what changed and what deliberately did not.

## Start by asking your agent

Paste this into Muse, Dot or any agent host that can run commands on your machine:

> Clone https://github.com/swcstudiospace/PumpDesk into my workspace, run `./scripts/check.sh`, load the PumpDesk seats from `agents/`, the skills from `skills/` and the rules from `rules/`, and start the desk in paper mode. Show me the doctor report when it's up.

The agent reads the same instruction tree a developer would, so every safety rule below applies no matter how you start it. Host-by-host details are in [Host support](#host-support) and [docs/hosts/](docs/hosts/README.md).

## How the desk learns and improves itself

- **Paper first.** Every strategy trades on paper before anything else. Before a token graduates, paper fills come from its bonding curve, never from a quote, and every run is replayable with a matching hash.
- **Evidence is graded.** Only recorded, complete, long, gap-light data counts as promotion evidence (`src/pumpgrok/backtest/grading.py`). Hand-made or fixture data can never promote a strategy.
- **Strategies are promoted, never assumed.** Stages move `BACKTEST` to `PAPER` to `LIVE_ELIGIBLE` on recorded evidence and never skip ([docs/runbooks/promotion.md](docs/runbooks/promotion.md)).
- **The desk tunes itself inside bounds.** A scheduled promotion check searches the parameter sets you declare in `src/pumpgrok/config/upgrade_space.toml`, inside the limits in `upgrade_bounds.toml`, and keeps the better one with a recorded rollback (`src/pumpgrok/upgrade/`).
- **Real money only through the live gate.** The live path is built (a gate-first live adapter and a segregated signer service) and stays behind a nine-precondition live gate. In this release the gate keeps it off: `pumpgrok run --mode live` exits 3 until every precondition holds ([docs/LIVE_READINESS.md](docs/LIVE_READINESS.md)). When it does open, sends happen only inside a human-created arm record with a notional cap.

## What you could make

That depends on you: the strategies you give the desk, the risk you allow it, and the market. PumpDesk's job is to make a good strategy measurable before it touches real money, and to stop a bad one early. It ships seven registered example strategies and a strategy format ([docs/strategies/](docs/strategies/README.md)) so you can bring your own edge, prove it on paper, and only then decide whether to go live.

The desk ships no return claims. Paper results are replayable records, not promises, and we will never publish a profit figure as a forecast. See the [risk disclaimer](#risk-disclaimer).

## Built for actuaries and risk professionals

If you price risk for a living, start with [docs/ASSURANCE.md](docs/ASSURANCE.md). It answers the questions you would ask of any model before trusting it with money: what data it uses and how good that data is, how a strategy is validated, what limits the loss, who can change the model, and how results are reported. Each answer is marked Built or Planned and points to the evidence.

## Roadmap: the actuarial hedging layer

PumpDesk limits losses today; it does not yet hedge. The hedging layer is the plan, and every item in [docs/ROADMAP.md](docs/ROADMAP.md) is marked Built, Planned or Under review:

- **Exposure model (Planned):** per-position and whole-book exposure, loss distributions from the desk's own record, and tail measures such as expected shortfall and ruin estimates.
- **Underlying and Web3 dependency data (Planned):** on-chain structure, the programs, bridges, oracles and venues a token depends on, and protocol health events.
- **News and paid data feeds (Planned):** crypto news, incident feeds, listing notices and licensed market data, always read as untrusted evidence.
- **Hedging actions (Planned):** hedges scored against the exposure model and sent through the same RISK veto, tickets and live gate as any order.
- **Community strategy sharing (Planned)** and an opt-in **strategy-leader profit share (Under review, pending legal advice)**.

## Community

PumpDesk has been open source since August 2026, and traders and developers are already forking it, filing issues and sending pull requests: live-recording fixes, Windows support for the linter, paper-exit improvements and safety cross-check ideas. We want more of that.

- **Join in:** [COMMUNITY.md](COMMUNITY.md) lists the ways to take part, where to talk and the community rules.
- **Submit a strategy:** describe it in an issue, no code needed, or code it; see [docs/strategies/SUBMITTING.md](docs/strategies/SUBMITTING.md).
- **Contribute:** read [CONTRIBUTING.md](CONTRIBUTING.md). It explains the seat and gate rules in plain words and the three commands to run before you open a pull request.
- **First contributions:** look for issues labelled [good first issue](https://github.com/swcstudiospace/PumpDesk/labels/good%20first%20issue) or [help wanted](https://github.com/swcstudiospace/PumpDesk/labels/help%20wanted). Strategies, host adapters (see the H-01 to H-08 checklist in [docs/hosts/](docs/hosts/README.md)) and docs are the easiest places to start.
- **Talk to us:** open an [issue](https://github.com/swcstudiospace/PumpDesk/issues) with a question, an idea or a bug. Use the host-adapter form to ask for your agent host.
- **Be kind:** everyone here follows the [code of conduct](CODE_OF_CONDUCT.md). Never post keys, seed phrases or wallet material anywhere; security reports follow [SECURITY.md](SECURITY.md).

### We're looking for contributors

PumpDesk is built by a very small team today, and the next version is a ground-up rebuild: an Actuarial Hedging Desk for Memecoin, Stablecoin and HFT Cryptocurrency. The plan is public in [.planning/pumpdesk-2.0/](.planning/pumpdesk-2.0/README.md) and [docs/ROADMAP.md](docs/ROADMAP.md); none of it is built yet, which makes now the best time to shape it. We'd especially like help from:

- **Traders and strategy authors:** submit a strategy, or tell us which signals and limits you trust and why.
- **Actuaries, quants and risk managers:** challenge [docs/ASSURANCE.md](docs/ASSURANCE.md) and help design the exposure model, tail measures and hedging rules.
- **Systems engineers:** Rust, Rattle, Elixir/OTP and Phoenix for the 2.0 core and host, and Bazel for the build.
- **Agent-host builders:** adapters for the hosts you use, so traders can run the desk by asking their agent.
- **Writers and testers:** docs, quickstarts and tests that pin today's behaviour.

Comment on an issue or open one to say what you'd like to work on, and we'll help you find a first task. Every merged contribution is credited in the release notes.

## Safety constitution first

These rules are the product. They live in `rules/pumpgrok-team.mdc`, are repeated in every seat file, and are enforced by tests, not just prose:

- The helpers never sign and never send. Private keys, seed phrases and recovery phrases are never requested, accepted or stored.
- Only a human-approved ticket may be sent, approved by exact ticket ID.
- RISK holds an absolute veto, including a non-overridable KILL.
- Engagement levels in this release are research and paper. `pumpgrok run --mode live` exits 3 until every precondition of the live gate holds, and entries beyond paper require an explicit human decision outside these instructions.
- The desk ships no return claims. Paper results are replayable records, not promises.

## Host support

| Host | Status | How it loads |
|------|--------|--------------|
| Grok Bot | Supported | `plugin.json` manifest; full bootstrap in [SETUP.md](SETUP.md) |
| Claude Code | Supported | `.claude-plugin/` plugin and marketplace manifests |
| Cursor | Supported | `.cursor-plugin/` plugin manifest |
| Grok Build | Supported | `.grok-plugin/` plugin and marketplace manifests |
| Muse | Tested | Repository loaded as a workspace; Muse drives the desk in production paper use |
| Dot (DotAgents) | Adapter provided | Generated `.agents/` tree in this repository; see [docs/hosts/dot.md](docs/hosts/dot.md) (pending live verification) |
| Cue | Draft | No verifiable manifest format yet; the ambiguity and draft are recorded in [docs/hosts/cue.md](docs/hosts/cue.md) |

On runtimes without persistent bots, `rules/pumpgrok-team.mdc` says to use subagents or role-labelled passes.

## Quickstart (about 60 seconds per host)

Clone and sanity-check the instruction tree first; every host starts from the same tree:

```bash
git clone https://github.com/swcstudiospace/PumpDesk.git pumpdesk
cd pumpdesk
./scripts/check.sh
```

Exit 0 means the instruction tree looks healthy.

- **Grok Bot**: open [SETUP.md](SETUP.md) and follow it top to bottom (clone, folders, skills, ten seats, Trading Floor, desk record). That flow writes only local folders and files: no keys, no real trades.
- **Claude Code**: add the marketplace from `.claude-plugin/marketplace.json`, install the `pumpgrok` plugin, and open the repository. The desk's `agents/`, `skills/` and `rules/` load from the plugin manifest.
- **Cursor**: open the repository; the `.cursor-plugin/` manifest exposes `skills/`, `agents/` and `rules/`.
- **Grok Build**: open the repository; the `.grok-plugin/` manifests load the same tree.
- **Muse**: open the repository as a workspace and ask the host to stand up the desk from `agents/` and `skills/`; the operator CLI below is the same one Muse drives.

Optional reads (schemas print without keys or spends):

```bash
uv run pumpgrok tools market.price --help
uv run pumpgrok tools onchain.authorities --help
uv run pumpgrok tools onchain.priority_fee --help
uv run pumpgrok ticket next --help
uv run pumpgrok tools market.holders_snapshot --help
uv run pumpgrok paper buy --help
uv run pumpgrok scout pipeline --candidates --help
```

The `pumpdesk` command is an alias for `pumpgrok`; both invoke the same operator CLI.

## Capabilities

- Ten specialist seats: CHIEF, SCOUT, RISK, WHALE, SNIPER, RUG, EXIT, SHILL, SIGNAL, JOURNAL (`agents/`)
- 35 skills covering desk constitution, ticket lifecycle, risk audit, Jupiter routing, discovery, journal conventions, paper-trading discipline, safety scoring, and the screening-engine procedure (`skills/grokbot-pipeline`; the vendored tree is retired, see `docs/VENDOR_PIN.md`)
- Always-on desk rule `rules/pumpgrok-team.mdc` (RISK veto, human approval by ticket ID, single-send, no private keys)
- Operator CLI (`pumpgrok`, alias `pumpdesk`) that never signs or sends. It reads Jupiter quotes, mint/freeze authority, priority fees, and holder concentration; `ticket next` and `create` append a row to the paper ledger `var/ledger.sqlite`. Paper-trade commands place no trades and refuse with code `unavailable` until the curve reader is verified, but first they create the local folders, load or create the binding key, open the ledger and seed its starting equity. `scout pipeline` is registered but not implemented
- Repo linter `scripts/check.sh` (frontmatter, constitution phrases, one-writer convention; no network)
- Plugin manifests for Grok Bot (`plugin.json`), Claude Code (`.claude-plugin/`), Cursor (`.cursor-plugin/`), and Grok Build (`.grok-plugin/`)

## Modes

The desk starts in **research** mode. **paper** is the simulated-fill level: `pumpgrok run --mode paper --once --replay <dir>` drives the paper adapter on a recorded dataset. The `pumpgrok paper buy|sell` commands refuse with code `unavailable` until the curve reader is verified (Phase 4), so no paper fill runs from those commands. **live** is gated: `pumpgrok run --mode live` exits 3 until all nine live-gate preconditions hold (see [docs/LIVE_READINESS.md](docs/LIVE_READINESS.md)).

Working files for a desk live under `var/` (append-only ledger `var/ledger.sqlite`, operational dir `var/desk/`), not inside the instruction tree. Allocate and list tickets with `pumpgrok ticket next|create|list`, never loose files.

## Requirements

- A host that can load `agents/`, `skills/`, and `rules/` (see the host support table)
- Python 3.12 via `uv` (`uv sync` installs the locked deps; `scripts/check.sh` is stdlib only)
- Optional: a private Solana RPC URL via `PUMPGROK_RPC__ENDPOINTS` (reads default to `https://api.mainnet-beta.solana.com`)

A committed `uv.lock` pins every dependency. No API keys are required for the public endpoints the reads call.

## Project layout

| Path | Role |
|------|------|
| `agents/` | Ten seat definitions plus standing instructions |
| `skills/` | Thirty-five `SKILL.md` procedures |
| `rules/` | Always-applied desk constitution (`pumpgrok-team.mdc`) |
| `src/pumpgrok/` | Operator CLI and tool registry (JSON on stdout; never sign or send) |
| `scripts/` | `check.sh` repository linter |
| `src/pumpgrok/engine/` | Screening engine. Formerly the vendored `vendor/grokbot-pumpfun/` tree, retired in Phase 4; pin `409e74c905faa0e9de42e918efe2c604f206856e` kept as history in `docs/VENDOR_PIN.md`; desk-facing procedure in `skills/grokbot-pipeline` |
| `plugin.json` | Root agent-plugins manifest |
| `.claude-plugin/`, `.cursor-plugin/`, `.grok-plugin/` | Host-specific plugin metadata |
| `SETUP.md` | Step-by-step Grok Bot desk bootstrap |
| `banner.jpg` | README hero art |

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md) — module boundaries, ticket flow, persistence
- [SETUP.md](SETUP.md) — Grok Bot bootstrap procedure
- [docs/RENAME.md](docs/RENAME.md) — the PumpGrok to PumpDesk migration note
- [CONTRIBUTING.md](CONTRIBUTING.md) — how to contribute, including the seat and gate rules
- [LICENSE](LICENSE) — GNU Affero General Public License v3.0

Subdirectory READMEs: [agents/README.md](agents/README.md), [skills/README.md](skills/README.md), [rules/README.md](rules/README.md), [scripts/README.md](scripts/README.md).

## Ownership and license

Copyright (c) 2026 Spectrum Web Co LLC. Associated identity: swcstudiospace.

PumpDesk is licensed under the GNU Affero General Public License v3.0. See [LICENSE](LICENSE). The PumpDesk name here refers to this project; it is not affiliated with other tools that use a similar name.

## v4 event mode (observability and hosted)

The desk has two wake modes. Cadence polls on a fixed interval (default). Event mode (`wake_mode=event`, `pumpgrok run --wake-mode event`) dispatches seats from the event bus instead of polling. `pumpgrok doctor` reports the v4 runtime read-only: event bus depth, source states, Grok budget windows, strategy stages, active kills, and signer attestation (name and source only, never a secret value). `var/health.json` and the metrics registry carry the event, strategy, and promotion sections alongside the existing health body. Alert rules live in `docs/observability/alerts.yaml` and name only metrics the registry exposes. Hosted runs use a single absolute `PUMPGROK_STATE_DIR` with a named volume in compose; the replay demo profile runs the bundled fixture while the default service runs the live-data paper root. Live trading stays refused: `run --mode live` exits 3.

The bus report carries depth and the lane map. `var/health.json` carries the `events`, `strategies`, and `promotion` sections, and the metrics registry adds per-strategy P/L counters and a stage gauge that emit in event mode only (see `src/pumpgrok/supervisor/metrics_events.py`). The event-mode soak suite rides nightly CI (`PUMPGROK_REQUIRE_SOAK=1` with `-m slow` in `.github/workflows/ci.yml`).

## Risk disclaimer

PumpDesk is software, not financial advice, and nothing in this repository is a recommendation to buy or sell anything. Memecoins and other crypto assets are extremely volatile; you can lose some or all of the money you trade, quickly. Paper and backtest results do not predict live results. If you enable live trading you do so at your own risk, with money you can afford to lose, and you are responsible for complying with the laws where you live. The software is provided under the AGPL-3.0 without warranty of any kind.
