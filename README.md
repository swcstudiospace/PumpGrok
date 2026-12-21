# PumpDesk

![PumpDesk banner](banner.jpg)

[![GitHub stars](https://img.shields.io/github/stars/swcstudiospace/PumpGrok)](https://github.com/swcstudiospace/PumpGrok/stargazers)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue)](LICENSE)
[![CI](https://github.com/swcstudiospace/PumpGrok/actions/workflows/ci.yml/badge.svg)](https://github.com/swcstudiospace/PumpGrok/actions/workflows/ci.yml)

PumpDesk is a ten-seat Solana memecoin trading desk packaged as agent instructions, 35 skills, a hard security constitution, and Python helpers that never sign or send. You load it into a host agent runtime (Grok Bot, Claude Code, Cursor, Grok Build, or Muse); the host's model does the reasoning, the desk supplies the seats, the skills, the rules and the read-only tools. It is not a trading bot, exchange client, or signer: private keys never enter the system, and only a human-approved ticket may be sent.

Version 0.1.0, the package version (see `pyproject.toml`). The project was formerly named PumpGrok; see [docs/RENAME.md](docs/RENAME.md) for what changed and what deliberately did not.

## Safety constitution first

These rules are the product. They live in `rules/pumpgrok-team.mdc`, are repeated in every seat file, and are enforced by tests, not just prose:

- The helpers never sign and never send. Private keys, seed phrases and recovery phrases are never requested, accepted or stored.
- Only a human-approved ticket may be sent, approved by exact ticket ID.
- RISK holds an absolute veto, including a non-overridable KILL.
- Engagement levels are research and paper only. There is no live-capital level on this desk: `pumpgrok run --mode live` exits 3, and entries beyond paper require an explicit human decision outside these instructions.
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
git clone https://github.com/swcstudiospace/PumpGrok.git pumpdesk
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

The desk starts in **research** mode. **paper** is the simulated-fill level: `pumpgrok run --mode paper --once --replay <dir>` drives the paper adapter on a recorded dataset. The `pumpgrok paper buy|sell` commands refuse with code `unavailable` until the curve reader is verified (Phase 4), so no paper fill runs from those commands. There is no live-capital level on this desk.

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

PumpDesk is licensed under the GNU Affero General Public License v3.0. See [LICENSE](LICENSE).

## v4 event mode (observability and hosted)

The desk has two wake modes. Cadence polls on a fixed interval (default). Event mode (`wake_mode=event`, `pumpgrok run --wake-mode event`) dispatches seats from the event bus instead of polling. `pumpgrok doctor` reports the v4 runtime read-only: event bus depth, source states, Grok budget windows, strategy stages, active kills, and signer attestation (name and source only, never a secret value). `var/health.json` and the metrics registry carry the event, strategy, and promotion sections alongside the existing health body. Alert rules live in `docs/observability/alerts.yaml` and name only metrics the registry exposes. Hosted runs use a single absolute `PUMPGROK_STATE_DIR` with a named volume in compose; the replay demo profile runs the bundled fixture while the default service runs the live-data paper root. Live trading stays refused: `run --mode live` exits 3.

The bus report carries depth and the lane map. `var/health.json` carries the `events`, `strategies`, and `promotion` sections, and the metrics registry adds per-strategy P/L counters and a stage gauge that emit in event mode only (see `src/pumpgrok/supervisor/metrics_events.py`). The event-mode soak suite rides nightly CI (`PUMPGROK_REQUIRE_SOAK=1` with `-m slow` in `.github/workflows/ci.yml`).
