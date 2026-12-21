# PumpDesk - codebase map

## Purpose

PumpDesk (formerly PumpGrok) is a ten-seat paper-first Solana memecoin trading desk in `src/pumpgrok/`.
The Python package, the CLI (`pumpgrok`, with `pumpdesk` as an alias in `pyproject.toml`), the
`PUMPGROK_*` environment variables and the file paths keep the `pumpgrok` name.
Live trading is enabled only by a human arm under docs/runbooks/go_live.md; v4 ships the path dormant, and every order is
approved or vetoed by risk before it reaches the paper fill path in
`src/pumpgrok/execution/paper_adapter/adapter.py`.

- Ten supervised seats (`bot-00-chief` through `bot-09-journal`) are defined in `ownership.yaml` and rostered in `src/pumpgrok/supervisor/scheduler/supervisor.py`.
- Seat prompts live in `agents/*.md` (ten seat files plus `agents/README.md`).
- The 35 tool skills live in `skills/*/` (35 directories, e.g. `skills/momentum-signals/SKILL.md`).
- Package version is `0.1.0` per `pyproject.toml` (`version = "0.1.0"`).
- Direction (planned, not built): PumpDesk is positioned as the Actuarial Hedging Desk for Memecoin and Cryptocurrency. The desk does not hedge today; the hedging layer is planned in `docs/ROADMAP.md`, and a proposed ground-up 2.0 rebuild (memecoin, stablecoin and HFT cryptocurrency) is planned in `.planning/pumpdesk-2.0/`. Neither is adopted into `.planning/ROADMAP.md`.

## Stack

Python 3.12 with `uv`-managed locked deps; lint, types, and tests are pinned in
`pyproject.toml` and wired as targets in `Makefile`.

- Runtime `3.12` is pinned by `pyproject.toml` (`requires-python`, `python_version = "3.12"`).
- Deps install via `make sync`, which runs `uv sync --frozen --group dev` from `Makefile`.
- Lint via `make lint`, which runs `ruff check .` and `ruff format --check .` from `Makefile`.
- Types via `make typecheck`, which runs `mypy src/` under `--strict` per `pyproject.toml`.
- Tests via `make test`, which runs `pytest -q -m 'not slow' --cov=pumpgrok` per `Makefile` (the soak suite is `make test-soak`).

## Layout

Product code lives in `src/pumpgrok/`; seat prompts, skills, rules, contracts,
fixtures, and operator scripts sit alongside it at the repo root.

- Supervised loop and replay entry points in `src/pumpgrok/supervisor/scheduler/` (`supervisor.py` for the tick loop, `serve.py` for `run_once_replay`).
- CLI verbs and flags in `src/pumpgrok/cli/` (`parsing.py` for flags, `verbs_state.py` for `run`; `run` has no `--rpc` flag, only `live serve --rpc` takes one).
- Settings and `PUMPGROK_*` env binding in `src/pumpgrok/config/settings.py`; section models such as `RpcSettings` in `src/pumpgrok/config/sections/`.
- Market tools in `src/pumpgrok/tools/market/` (e.g. `src/pumpgrok/tools/market/price.py`).
- Execution and paper fills in `src/pumpgrok/execution/` (e.g. `src/pumpgrok/execution/paper_adapter/adapter.py`).
- Risk engines and gates in `src/pumpgrok/risk/` (e.g. `src/pumpgrok/risk/engine/core.py`).
- Replay clock, fixtures, and runner in `src/pumpgrok/replay/` (e.g. `src/pumpgrok/replay/runner.py`).
- Seat prompts in `agents/` (ten role files such as `agents/risk.md` plus `agents/README.md`).
- Tool skills in `skills/*/` (35 directories, each with `skills/<name>/SKILL.md`).
- Generation rules in `rules/` (e.g. `rules/pumpgrok-team.mdc`).
- Event and tool contracts in `contracts/` (`contracts/events/`, `contracts/tool-rosters/`).
- Tests and replay fixtures in `tests/` (e.g. `tests/fixtures/replay/smoke`).
- Operator scripts in `scripts/` (e.g. `scripts/check.sh`).
- Separate services in `services/` (`services/desk-gateway/`, and the dormant `services/desk-signer/`, compose profile `live`).

## Commands

Only commands verified against `Makefile` and `src/pumpgrok/cli/` are listed
here. Full gate bundle is `make check` (see `Makefile`).

- `make lint` lints and format-checks via `ruff` as defined in `Makefile`.
- `make typecheck` runs `mypy src/` under `--strict` as defined in `Makefile`.
- `make test` runs the fast suite via `pytest -q -m 'not slow'` as defined in `Makefile`.
- `./scripts/check.sh` runs the repo consistency checks referenced by `Makefile`.
- `uv run pumpgrok run --mode paper --once --replay tests/fixtures/replay/smoke` runs one offline paper cycle over `tests/fixtures/replay/smoke` (see `src/pumpgrok/cli/verbs_state.py`).
- `uv run pumpgrok run --mode paper --serve --replay tests/fixtures/replay/smoke` serves `/healthz` and `/metrics` in a replay loop; `src/pumpgrok/cli/verbs_state.py` requires `--replay <dir>` without `--once` for `run --serve`, and refuses the start until the required paper inputs are present (the `onboarding list` verb names them).
- `uv run pumpgrok doctor` prints effective config and killswitch state via `src/pumpgrok/cli/verbs_ops.py`.

## Architecture

One supervisor tick drives ten seats in roster order; risk approves every order
and paper fills settle against the curve account.

- Ten-seat tick loop lives in `src/pumpgrok/supervisor/scheduler/supervisor.py`; due seats start in roster order each tick (`TICK_S = 1.0` in that file).
- One-shot replay: `run_once_replay` in `src/pumpgrok/supervisor/scheduler/serve.py` calls `open_replay_runtime` in `src/pumpgrok/supervisor/scheduler/replay_runtime.py`, which builds a `PaperAdapter` (inside `open_replay_runtime`).
- Pre-graduation fills come from bonding-curve reserves via `src/pumpgrok/execution/paper_adapter/adapter.py`, never from a quote.
- `src/pumpgrok/tools/market/price.py` reads the curve account with `getAccountInfo` and decodes it with `src/pumpgrok/tools/onchain/curve_layout.py`; it has no Jupiter path.
- `src/pumpgrok/tools/exec/quote.py` routes through the `ExecutionAdapter` from `src/pumpgrok/core/adapter.py` and is informational only, never the fill price.
- `src/pumpgrok/tools/market/jupiter.py` holds only the informational Jupiter Swap V2 order URL in `QUOTE_URL`; it never calls `/execute`.
- Serve mode is the replay loop with `/healthz` and `/metrics` in `src/pumpgrok/cli/verbs_state.py` (`_serve_replay_loop`); it is paper-only with no live path.

## Conventions

Units, ratios, time, and config follow the rules below; grep the cited file
before inventing a second convention.

- Money is integer lamports (`int`) converted once at load via `src/pumpgrok/core/units.py` (see `src/pumpgrok/core/risk_budget.py`).
- Ratios and prices are `Decimal` only, never `float` (e.g. `price: Decimal` in `src/pumpgrok/tools/market/price.py`).
- Time comes from the injected `Clock` in `src/pumpgrok/replay/clock.py`, re-exported by `src/pumpgrok/core/ids.py`; `WallClock` is production, `FixtureClock` is replay.
- Config arrives via `PUMPGROK_*` env vars bound in `src/pumpgrok/config/settings.py` (nested delimiter `__`, e.g. `PUMPGROK_RPC__ENDPOINTS`).
- RPC endpoints are keyless URLs (`RpcSettings.endpoints` in `src/pumpgrok/config/sections/core.py`, default `https://api.mainnet-beta.solana.com`); `run` has no `--rpc` flag in `src/pumpgrok/cli/parsing.py`.
- Every file resolves to exactly one owning seat via `ownership.yaml` (last match wins; validate with `ci/gates/check_ownership.py`).

## GSD artifact

Planning state and per-task evidence live outside the product tree.

- Active phase plans, context, and summaries live in `.planning/phases/` (Phases 13 to 20, e.g. `.planning/phases/20-pumpdesk-oss-upgrade/20-SUMMARY.md`).
- Closed milestones are archived in `.planning/milestones/` (e.g. `.planning/milestones/v3-phases/07-documentation-upgrade/`).
- The proposed PumpDesk 2.0 plan lives in `.planning/pumpdesk-2.0/` and is not yet adopted into `.planning/ROADMAP.md`.
- Per-task machine receipts live in `.receipts/<bot>/<task>.json` (see the `gates` target in `Makefile`).
- Prompt sources and generated agent templates are checked by `scripts/assemble-prompts.sh` and `scripts/generate-templates.py`.

## Safety

Paper-only by default; live mode refuses to start unless every precondition defined in
`src/pumpgrok/execution/live/live_gate.py` is met (`_run` in `src/pumpgrok/cli/verbs_state.py` enforces it).

- `run` accepts `--mode paper --once --replay <dir>` (one cycle), `--serve --replay <dir>` (loop), `--record <dataset> --duration <seconds>` (records and seals a live-paper dataset under `var/datasets/`; needs an RPC endpoint; refused with `--replay`), and `--record <dataset>` without `--duration` (seals a dataset from `--replay <dir>` or the bundled smoke fixture). `--duration` without `--record`, and other combinations, exit not-implemented (`src/pumpgrok/cli/verbs_state.py`, `_run` and `_mode_refusal`).
- `run --mode live` evaluates `LiveGate` in `src/pumpgrok/cli/verbs_state.py` (`_run_start_block`) and refuses with exit code `3` (`EXIT_LIVE` in `src/pumpgrok/cli/codes.py`) when any of the nine preconditions is unmet.
- Secrets arrive only as `PUMPGROK_*` env vars per `src/pumpgrok/config/settings.py`; key-bearing endpoint values are refused at startup (see `RpcSettings` in `src/pumpgrok/config/sections/core.py`).
- Paid-provider keys travel in `api_key` and are sent as a header, never embedded in endpoint URLs (see `src/pumpgrok/config/sections/core.py`).

## Known gaps

Assumptions and path differences the reader must not mistake for verified fact.

- Curve decoding accepts only the 49-byte token-first layout, marked VERIFIED by human review in `src/pumpgrok/tools/onchain/curve_layout.py` (`LAYOUT_STATUS`); the 166-byte extended layout is refused, and the 85 SOL completion threshold is still marked `[ASSUMED]` there.
- `pumpgrok paper buy|sell` refuses with code `unavailable` before any fill (`_TRADE_UNAVAILABLE` in `src/pumpgrok/cli/codes.py`).
- `run --once --replay` exercises the `PaperAdapter` path via `run_once_replay` in `src/pumpgrok/supervisor/scheduler/serve.py`, while `run_replay` in `src/pumpgrok/replay/runner.py` writes the checkpoint verdict row first and does not run the paper adapter.
- `run --record` and `live serve` are implemented (`_run_record` in `src/pumpgrok/cli/verbs_state.py`; `_live_serve` in `src/pumpgrok/cli/verbs_ops.py`). Their tests use fixtures and read-only doubles; no live RPC run is recorded in this repository. Phase 16 criterion 1 is deferred to deployment (16-PLANS-INDEX.md row J).
- Hedging, stablecoin support, HFT and profit sharing are not built (`docs/ROADMAP.md`, `.planning/pumpdesk-2.0/`).

## v4 event mode

The desk runs in cadence mode by default and supports event mode via `--wake-mode event`. `pumpgrok doctor` reports bus depth, source states, Grok budget windows, strategy stages, kills, and signer attestation read-only. `run --mode live` is refused with exit 3 on every default start, in either wake mode; only a human arm under docs/runbooks/go_live.md can meet all nine live-gate preconditions.

Doctor reports bus depth and the lane map. `var/health.json` carries the `events`, `strategies`, and `promotion` sections, and the registry adds per-strategy P/L counters and a stage gauge that emit in event mode only (see `src/pumpgrok/supervisor/metrics_events.py`). Alert rules name only registry metrics (`docs/observability/alerts.yaml`). The event-mode soak suite rides nightly CI (`PUMPGROK_REQUIRE_SOAK=1` with `-m slow`).
