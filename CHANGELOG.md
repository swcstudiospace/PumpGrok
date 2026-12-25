NOTE: prelude hash lines below are pre-repin measurements (b69c2959/bdcbe2d3, 2026-11-22). Enforced pins today: smoke-10m SH0032=1dffa784 and trading b15d4ab6 after the PR-consolidation repin (pin_support.py, trading_smoke.json); phase sections below carry the repinned family.
Phase 17: smoke-10m events.hash before: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
Phase 17: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
Phase 17: trading-smoke events.hash before: bdcbe2d321eea3e4ff814e91434f5ffb8ab84963cea1237c2f453500f5093e54
Phase 17: trading-smoke events.hash after: bdcbe2d321eea3e4ff814e91434f5ffb8ab84963cea1237c2f453500f5093e54

Phase 16: smoke-10m events.hash before: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
Phase 16: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
Phase 16: trading-smoke events.hash before: bdcbe2d321eea3e4ff814e91434f5ffb8ab84963cea1237c2f453500f5093e54
Phase 16: trading-smoke events.hash after: bdcbe2d321eea3e4ff814e91434f5ffb8ab84963cea1237c2f453500f5093e54
Phase 15: smoke-10m events.hash before: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
Phase 15: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
Phase 15: trading-smoke events.hash before: bdcbe2d321eea3e4ff814e91434f5ffb8ab84963cea1237c2f453500f5093e54
Phase 15: trading-smoke events.hash after: bdcbe2d321eea3e4ff814e91434f5ffb8ab84963cea1237c2f453500f5093e54
# Changelog

All notable changes to PumpGrok are recorded here. The format follows Keep a Changelog.

## [Unreleased] - PumpMuse v5: live-data paper desk, Phase 2 loop, observability & audit

### Fixed

- Restarts no longer lose supervisor state: each buy candidate, seat restart
  budget and failing exit is a persisted phase node. A resumed serve never
  places a past candidate again; a repeatedly failing exit is held, escalated
  once (`exit_held`) and reproposed every 30 s; an `unknown` sell waits for
  `state resume --seat bot-06-exit`.
- A gateway call that times out now reports `unknown` (do not retry) instead
  of `internal_error`.
- `/livez` answers 200 while the loop runs, the health server drops clients that
  never send a request, a missing genesis equity no longer aborts the
  supervisor tick, and a promotion stage change lands in one transaction.
- The `desk-signer` image builds again (full base-image digests, no missing
  `COPY` source). CI now builds both images and `make check` runs the gateway
  and signer test suites.
- Compose services now receive their settings as per-service Docker secrets
  from `./.secrets/` (`pumpgrok.env`, `desk-gateway.env`, `desk-signer.env`)
  and load them at start; each service needs its files to exist. The gateway
  starts inside its container, and the signer no longer publishes a port.
- The desk signer refuses destinations that are not listed
  (`DESK_SIGNER_DESTINATIONS`), caps the total signed per UTC day, survives a
  failed message, and offers `pending` and `reconcile` operator commands.
- The review workflow installs its fallback CLIs from checksum-pinned
  artifacts.

### Removed

- The unused `HostedHealthServer` and `Supervisor.serve_forever`.

### Changed

- The project's display identity is now **PumpDesk** (formerly PumpGrok):
  the desk runs on several AI agent hosts, so the name no longer names a
  single host. README, SETUP and the plugin/marketplace manifests carry
  the new name, a `pumpdesk` console command sits alongside the untouched
  `pumpgrok` command, and `docs/RENAME.md` records the migration. The
  Python package name, the `PUMPGROK_*` environment variables, the plugin
  machine names and the AGPL-3.0 licence are unchanged.
- `live serve` now obeys the operator kill latch (`var/desk/KILLSWITCH`,
  including `FLATTEN`) and the operator ledger's halt and kill rows. Its exit
  rules run on a timer as well as on ticks, and a websocket session waits out
  a reconnect before sending.
- The GitHub repository was renamed to **swcstudiospace/PumpDesk** on
  2026-12-21; old links, stars and forks redirect, and a source tarball now
  unpacks to `PumpDesk-main`. Install links in the manifests and SETUP point
  at the real repository, and `scripts/check.sh` now bans the old
  placeholder organisation everywhere (PRs #238, #240, #241, #248).
- Documentation refresh for the new name and direction: the README carries
  the Actuarial Hedging Desk positioning, a call for contributors and a risk
  disclaimer; root docs, reference docs and runbooks were checked against
  the code (the go-live runbook and the live-readiness record now match the
  live gate); dated design and decision records carry status notes; and
  `docs/ROADMAP.md` separates built, planned, under-review and exploring
  work, including the proposed PumpDesk 2.0 rebuild for memecoin,
  stablecoin and HFT cryptocurrency (PRs #242, #244 to #246, #249 to #252).

### Security

- `filelock` in `uv.lock` moved from 4.2.4 to 4.7.0, clearing 30 Dependabot
  alerts on a dev-only dependency (PR #239). GitHub private vulnerability
  reporting is enabled and SECURITY.md points reporters at it (PR #243).

### Added

- Live-data paper desk (`live serve`) trading on live Solana data in paper mode:
  live-adapter slices (PR #173), PumpMuse planning (PR #174), live feed and
  websocket serve path (PRs #175, #176), paper entry admission and PaperAdapter
  entries (PRs #177, #179, #180), the live paper trading root and serve trading
  path (PRs #178, #181), canonical spot price (PR #182) and serve trading fixes
  (PR #183). The 4-week paper window opened 2026-12-02/03.
- Serve resilience and observability bounds: websocket recovery (PR #184), tick
  ordering (PR #185), live-obs capacity bounds (PR #186), durable blind last-good
  and blind flatten (PRs #187, #188), startup subscribe retry (PR #189).
- Phase 2 backtest gap policy (BT-11, opt-in at the evaluation layer): replay
  waiver (PR #193), PaperAdapter.flatten_at_gap (PR #194), segmented replay
  drive (PR #195), evaluation arming (PR #197).
- Phase 2 recorder metadata evidence: the candidate filter credits metadata_uri
  (PR #200) and recordings persist token metadata evidence (name, metadata_uri,
  created_ts_utc, distinct-buyer count) via a shared MetadataBook (PR #201).
- Reporting: `pumpgrok report --ledger PATH` selects the ledger to report on
  (default unchanged), so the accumulated live-serve paper record is reportable
  read-only (SPE-41358).
- v5 milestone audit: `.planning/milestones/v5-MILESTONE-AUDIT.md` reconciles
  Phases 0-5, closes the Phase 19 gap record (PRC-08 via PR #169; Phase 18
  changelog lines via PR #165) and inventories PRs #173-#201 (SPE-41359).

### Changed

- Daily trade cap and daily-loss halts scope to the UTC calendar day in the
  ledger fold (PRs #190, #191).
- Paper-only halt exemptions, paper overlay only (live budget unchanged):
  5% daily-loss halt (PR #192) and 15% drawdown halt (PR #196). Both
  exemptions MUST be removed before any live trading.
- CI: self-hosted guard transition (PR #198).

### Safety

- Live trading remains refused: `pumpgrok run --mode live` exits 3 on every
  PR above. No keys, no arm records, no live adapter enablement.

## [Unreleased] - v4 Phase 19: observability, docs, hardening and milestone audit

### Verification

- Phase 19: smoke-10m events.hash before: 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700
- Phase 19: smoke-10m events.hash after: 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700 (equal to before)
- Phase 19: trading-smoke events.hash before: b15d4ab6b8f744970e3b1e13c888a305261ff4cd398daa49f257619d3bcb95ea
- Phase 19: trading-smoke events.hash after: b15d4ab6b8f744970e3b1e13c888a305261ff4cd398daa49f257619d3bcb95ea (equal to before)
- Baseline is the owner-confirmed value per D19-4 (ROADMAP criterion 11 names b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d; the 2026-11-17 amendment moves the baseline to 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700, owner-confirmed 2026-11-28 HITL, same ruling as D17-1/D18-5). Trading-smoke value read live from tests/fixtures/replay/pins/trading_smoke.json, never hard-coded. After values measured on this head; this phase moves neither hash.
- Closeout: requirements PRC-06, PRC-03; this entry satisfies criteria 9 and 11 (one journal CHANGELOG entry and the chief close record for Phase 19; both pairs recorded and equal before and after). Phase 11-17 entries stand as closed; Phase 18 lines land via bot-09-journal/phase-18-changelog (18-11), which merges before this branch.
- Per-phase closeout (criterion 9 loop, D19-4 literal): the Phase 14-17 sections already carry smoke-10m after lines at the enforced baseline; the pre-repin phases are re-verified here at the Phase 19 head (this phase moves neither hash; the pin tests below hold). Phase 18 is not duplicated here; its lines land via bot-09-journal/phase-18-changelog (18-11), which merges before this branch.
- Phase 11: smoke-10m events.hash after: 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700 (closeout re-verified at Phase 19 head; the Phase 11 section below records the pre-repin b69c2959 value)
- Phase 12: smoke-10m events.hash after: 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700 (closeout re-verified at Phase 19 head; the Phase 12 section below records the pre-repin b69c2959 value)
- Phase 13: smoke-10m events.hash after: 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700 (closeout re-verified at Phase 19 head; the Phase 13 sections below record the pre-repin b69c2959 value)
- Merge order: 18-11 first, then this branch; Phase 19-scoped lines only, no duplicate Phase 18 entry here.

## [Unreleased] - v4 Phase 18: dormant live path, amendment-gated

### Changed

- Criterion 1 paper smoke is deferred to deployment by owner decision (D18-7): `run --mode paper --once --replay tests/fixtures/replay/smoke` exits 1 in this checkout (roster tools lack operator authority).

### Verification

- Phase 18: smoke-10m events.hash before: 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700
- Phase 18: smoke-10m events.hash after: 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700 (equal to before)
- Phase 18: trading-smoke events.hash before: b15d4ab6b8f744970e3b1e13c888a305261ff4cd398daa49f257619d3bcb95ea
- Phase 18: trading-smoke events.hash after: b15d4ab6b8f744970e3b1e13c888a305261ff4cd398daa49f257619d3bcb95ea (equal to before)
- Baseline is the owner-confirmed value per D18-5 (ROADMAP criterion 20 names b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d; the 2026-11-17 amendment moves the baseline to 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700, owner-confirmed 2026-11-28, same ruling as D17-1). After values measured on the merged head; this phase moves neither hash.
- Criterion 1 is deferred; see Changed.
- Closeout: requirements RSK-04 (live parts only), RSK-06, RSK-09, LIV-03 to LIV-20, PRC-07; amendment-wait plans 18-03 to 18-06, 18-08 and 18-09 merge only after the owner-approved 18-07 PR (D18-2) and are recorded in 18-SUMMARY and the 18-10 closeout receipt, never marked passed. This entry satisfies criterion 20 (PRC-03): both pairs recorded and equal before and after.

## [Unreleased] - v4 Phase 17: risk hardening and promotion lifecycle

### Added

- Strategy exposure slice and strategy-scoped kills (RSK-01, RSK-02, RSK-08); the decision cache key holds strategy_id.
- Entry checks and mint lists (RSK-05).
- Promotion stages as ledger rows with fail-closed thresholds, gate reuse and demotion (PRM-01 to PRM-04, PRM-06; S-B4, S-P2).
- Event-driven promotion evaluator with no timers and no Grok call (PRM-05), and an explicit promotion mode (S-P1).
- Event desk composition root (RT-03) at `supervisor/` (supersedes the PR-branch `events/` path).
- Restart recovery from the ledger (RT-04, narrowed): probation, the desk-wide watch set, exit deadlines and exit peaks. Tapes start empty.

### Fixed

- Feed health and loss-velocity breaker fixes (RSK-03; S-B1, S-B2). An already-active halt returns an explicit verdict.

### Changed

- The entry gate is wired into the paper path by an owner-approved cross-seat change in the paper factory.
- Criterion 1 paper smoke is deferred to deployment by owner decision (D17-2).
- Moved to Phase 18 by owner decision 2026-11-18: the live-side RSK-04 work and tape restore.

### Verification

- Phase 17: smoke-10m events.hash before: 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700
- Phase 17: smoke-10m events.hash after: 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700 (equal to before)
- Phase 17: trading-smoke events.hash before: a4461e80f926e46f9d5b85b0305c41fb44c72b63a875369e2b825ea8b7cd9404
- Phase 17: trading-smoke events.hash after: a4461e80f926e46f9d5b85b0305c41fb44c72b63a875369e2b825ea8b7cd9404 (equal to before)
- At the integration head this run lands on: make lint, make typecheck and ./scripts/check.sh exit 0 (orchestrator gate run 2026-11-26); full suite result recorded on the merge PR CI.
- Criterion 1 is deferred; see Changed.
Status: partial. Core code is on main (2026-11-22 integration commits c96e993 event desk, cb91cf6 restart recovery). Exit-sell guard (S-X1) and a persisted promotion cursor are absent (no try/except in exit_rules _sell; no meta cursor in promotion/event_desk); desk tests test_event_desk_holder_flag, test_exit_sell_guard, test_promotion_cursor_restart remain to port (PRs #98-#100 still open).

## [Unreleased] - v4 Phase 14: event-driven desk and Grok gateway

### Added

- Single Grok gateway (`src/pumpgrok/grok/`): deterministic prefilter that skips before budget spend, sanitizer plus strict JSON parse, canonical cache key of ints/strings with per-agent TTLs, in-flight coalescing, layered persisted budget with reserve share, hash-only gateway ledger, and a replay backend that raises on a miss. Four agents run behind it; the signal seat never calls the vendor agent directly. Fallback ladder keyed by `signal_scoring_mode` with a breaker and half-open probe.
- Supervisor event-mode wake: closed `SEAT_WAKES` dispatch, allowed-timer set (only `wake`), `--wake-mode {cadence,event}` defaulting to cadence, and event/Grok metric families registered only in event mode. Ten seat cycle bodies run on wakes with pinned golden hashes; the DeterministicBus under fixture_compat reproduces the legacy smoke-10m hash exactly.
- Operator onboarding: snapshot-pinned input inventory, `doctor --json` readiness records (presence and source only), paper start gate, seat access grants only as operator-choice ledger rows, wallet base58 plus Ed25519 curve-point validation, RPC host-only choice records, empty x.ai key counts as missing, HMAC confirmation key forbidden in live.
- Hermes cron cutover: five superseded jobs disabled (not deleted) in `hermes/cron/jobs.yaml`, `docs/runbooks/events.md`, doctor refusal in event mode, read-only time-sync probe. Idle-zero-Grok CI gate (`ci/gates/check_idle_grok.py` wired into `run_all.py`, `Makefile`, `ci.yml`). Grok measurement (`scripts/measure_grok_calls.py`) and the `evidence-50` fixture (60 admitted candidates, ratio 0.1875).

### Verified

- Phase 14: smoke-10m events.hash before: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Phase 14: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Phase 14: trading-smoke events.hash before: bdcbe2d321eea3e4ff814e91434f5ffb8ab84963cea1237c2f453500f5093e54
- Phase 14: trading-smoke events.hash after: bdcbe2d321eea3e4ff814e91434f5ffb8ab84963cea1237c2f453500f5093e54
- Phase 14: events-smoke-10m golden hash: 888e1849dca763a0ecbc088e873969f5c8da7fee63031bca7310f58203f2204c
- Phase 14: events-soak-3d golden hash: c08ad0ddddfd44de00590c9fc2f5f80b6852aa428e3d05ec1f4d26d8a7194e70
- Phase 14: `scripts/probe_curve_layout.py` deleted with all references removed.
- `pumpgrok run --mode live --once` exits 3. No contracts/ file changed.
## [Unreleased] - v4 Phase 16: backtest v2 and autonomous evaluation

### Added

- Metrics v2: seven metrics and round trips (plan 16-01, BT-08, BT-09; commit a3696ec).
- Replay trim and import, the feed.jsonl recorder contract, and rebuild-ticks from the recorded feed (plan 16-04; commits 6a65c40, f776c7f, 0953087).
- Event source and strategy-aware replay (plan 16-02; commit c00dfe3).
- Grade evidence and segment gaps (plan 16-03; commit 338528e).
- Autonomous scheduler and evidence provider (plan 16-05; commit ebab2df).
- Strategy backtest verb prints Metrics v2, and a per-strategy report section (plan 16-06; commits bf74098, dca5105).
- run --record and live serve on the paper root (plan 16-08; commit ea2a22d). Live serve is paper-only, and run --mode live --once exits 3 (owner decision 2).
- Publication is a JournalNote with NoteKind verdict, and no event kind was added (owner decision 6). The ledger and core packages have no diff from 5fa947b to f05381d.

### Fixed

- Phase 16 guard regressions cleared (acea4b3); backtest lint and type errors cleared (57b2fec); cli and datafeed lint cleared without behaviour changes (fb1f6cf).
- Deterministic record clock for the run --record tests, so they no longer depend on CPU load (6dd3912).

### Changed

- Criterion 1 paper smoke is deferred to deployment by owner decision (16-PLANS-INDEX.md row J). The CI receipt allowlist admits .receipts/*/16-*.json (commit 81ddc31).

### Verification

- Phase 16: smoke-10m events.hash before: 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700
- Phase 16: smoke-10m events.hash after: 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700
- Phase 16: trading-smoke events.hash before: a4461e80f926e46f9d5b85b0305c41fb44c72b63a875369e2b825ea8b7cd9404
- Phase 16: trading-smoke events.hash after: a4461e80f926e46f9d5b85b0305c41fb44c72b63a875369e2b825ea8b7cd9404
- Phase 16 before values were measured at 5fa947b, the integration head before the first Phase 16 merge (22dd90b). After values were measured at f05381d.
- At f05381d, make lint, make typecheck, make test and ./scripts/check.sh exit 0 (coverage 91.30 percent, floor 89.9 percent). Criterion 1 is deferred; see Changed.
## [Unreleased] - v4 Phase 15: strategy framework and multi-strategy paper

### Changed

- Paper fee default is fee model v2 (commits `a2b9045`, `0b843d4`), which charges ATA rent on the first buy. The trading-smoke pin was re-pinned once, by owner approval, for this change. Rows 149, 150, 151 and 155 changed; every other row is unchanged.
- Strategy framework (plans 15-01 to 15-06): frozen Strategy protocol and static registry; paper-event overlay (6 open positions, 40 trades per day; live stays at 3 and 20); runtime with per-strategy capital slices and attribution; legacy_screening through the runtime; three baseline strategies (momentum_breakout, new_launch_sniper, mean_reversion) with fixture datasets; live-data paper root (paper only, RPC endpoint passed by the caller); intent router to exec.place, which refuses and journals below autonomous-paper and approves nothing.

### Verification

- Phase 15: smoke-10m events.hash before: 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700
- Phase 15: smoke-10m events.hash after: 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700 (equal to before; seq 146, events read 41)
- Phase 15: trading-smoke events.hash before: 106495a9e335ada1b2407811feda000eb6cd32dbae10372209b9ddf697161627
- Phase 15: trading-smoke events.hash after (fee model v2 before the refund-era pin below; superseded): cac36d18896f6f36a7a5ab515047d309190b836a9a6370a780334a4bc9085a62
- Phase 15: trading-smoke seq and row count before and after: 155 and 155 (events read 5 in both)
- Phase 15 (refund era): trading-smoke events.hash before: 106495a9e335ada1b2407811feda000eb6cd32dbae10372209b9ddf697161627
- Phase 15: trading-smoke events.hash after: a4461e80f926e46f9d5b85b0305c41fb44c72b63a875369e2b825ea8b7cd9404 (refund era, final pin); seq 155, row count 155, events read 5
- Phase 15 (refund era): smoke-10m events.hash unchanged: 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700
- Phase 15 (refund era): the 24 characterization digests and the event smoke golden (tests/desk/test_event_golden_hashes.py) are re-pinned to values from a fresh run. Event smoke ledger events.hash: f6a8a6fa99dde55e304fb7caf4d3f696fb400c01f110cd16652fd8dedfef7747 before, 0c7cf490cd08b25864148df2150938b023bcc871b8db97af08389b9bbc572b28 after; seat trace unchanged at 24357f1df0521e2203e1f7e18dd473850e58517975b63ed97298b1dea1ddae02
- Phase 15 (refund era): test_one_buy_flows_to_curve_priced_fill expected network cost is 1497440 (fee model v2: 9000 plus the first-buy rent 1488440)
- Phase 15 starts at the Phase 14 close, where smoke-10m already measures 1dffa784 (Phase 14 entry below). The b69c29... value that the Phase 15 plan text cites is the Phase 14 before value, not a Phase 15 starting value.
- Owner decision 1: one trading-smoke re-pin, recorded in the two trading-smoke lines above. Strategy parameters are PENDING OWNER APPROVAL (see docs/runbooks/strategies.md); they are proposals inside bounds, not final pins.
## [Unreleased] - v4 Phase 14: replay operator grants

### Changed

- Replay builds its registry with the operator gate (commit `e2dca99`). The replay ledger held no operator grants, so every roster tool was denied and the replay pins measured that denial.
- Serve no longer runs the scheduled promotion check. `cli/promotion.py` drops `make_promotion_check`, and `run --serve` no longer loads the declared space. Promotion stays human-invoked through `run_promotion_check(automatic=False)`. `serve_replay` and `serve_fixture_timeline` drop their `promotion_check` and `store` parameters; `rules_reload` still runs at each tick boundary.
- `open_replay_runtime` seeds one replay-scoped `ConfigChanged` row per (seat, roster tool) into the replay ledger (`src/pumpgrok/replay/grants.py`). Each row is labelled `by=replay:seed`, is stamped at the fixture's first event, and carries a fixed idempotency key. `ReplayGrants` admits a (seat, tool) only when the replay ledger holds its seeded row. Seeding never reads or writes `var/operator` or the live ledger, and it writes no `human:` label.
- Re-pinned replay hashes. The seeded rows are new ledger events, so the event hash and chain length move. The fixture events read (41 and 5) are unchanged, and every pre-existing trading row is unchanged apart from its seq.
- Phase 14: smoke-10m events.hash before: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Phase 14: smoke-10m events.hash after: 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700
- Phase 14: smoke-10m seq before: 2, after: 146 (events read 41 in both)
- Phase 14: trading-smoke events.hash before: bdcbe2d321eea3e4ff814e91434f5ffb8ab84963cea1237c2f453500f5093e54
- Phase 14: trading-smoke events.hash after: 106495a9e335ada1b2407811feda000eb6cd32dbae10372209b9ddf697161627
- Phase 14: trading-smoke seq and row count before: 11, after: 155 (events read 5 in both)
## [Unreleased] - v4 Phase 13: curve truth, live market data and recorder

### Added

- Token-first 49-byte curve layout decoded as VERIFIED with reviewed_by human:Ove (`LAYOUT_STATUS`). The 166-byte extended layout stays ASSUMED and fails closed; no offsets were invented. Pump event decoder `EVENT_DECODE_STATUS` VERIFIED with reviewed_by human:Ove.
- Read-only, rate-limited live feed (`datafeed/portal.py`, `datafeed/logs.py`) with a bounded watch set, mint book, resync and recovery, bridged onto the Phase 12 bus. Portal frame field names remain ASSUMED until a live probe confirms them.
- Recorder seals self-verifying datasets with `gaps.jsonl` in the sealed manifest, recovers a torn final line on startup, and closes open gaps at seal time (REC-01, REC-02).
- Paper factory (`execution/paper_factory.py`) is the only paper-adapter construction path. Fee model v2 is selectable with v1 still the default. Live composition takes an exact `LivePriceSource`; BUY entries remain refused.

### Changed

- Strict price provenance gate: `rpc_curve_price_allowed` admits only verified replay provenance. Live RPC prices never admit entry; supplied marks without provenance degrade to gaps. Owner decision (accept-degrade); no live-feed provenance was added.
- Characterization and risk tests moved to verified replay setup. Ledger source label is now `replay` for those harnesses, forcing 26 digest re-pins. Four scenarios changed outcome from refusal to fill under verified replay; two refusal tests were retired by owner approval (refusal coverage remains in the gate tests).
- Phase 13 replay hashes: the smoke-10m event stream is unchanged.

### Verification

- Full `make test`, `make lint`, `make typecheck`, `./scripts/check.sh`, the smoke replay, and `run --mode live --once` (exit 3) pass on the Phase 13 integration head.
- Phase 13: smoke-10m events.hash before: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Phase 13: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Phase 13: trading-smoke events.hash before: bdcbe2d321eea3e4ff814e91434f5ffb8ab84963cea1237c2f453500f5093e54
- Phase 13: trading-smoke events.hash after: bdcbe2d321eea3e4ff814e91434f5ffb8ab84963cea1237c2f453500f5093e54
## [Unreleased] - v4 Phase 12: event runtime core

### Added

- A typed event library under `src/pumpgrok/events/`: one `EventKind` catalog, lane bus, sidecar sqlite at `var/desk/events.sqlite`, deterministic drain, and `SourceSupervisor`. It is not wired into the supervisor. Event ids include required `occurred_at`.
- Ten v4 settings sections, config-gated off. `events.wake_mode` is `cadence` only. `events dlq replay` moves a row from the DLQ to pending in one transaction.

### Fixed

- Phase 12 late terminal handoff: bounded shutdown preserves live workers' outcome ownership. Repeated shutdown retries the retained terminal DLQ handoff after storage recovery without resnapshotting consumed queued work, replaying stale prices or duplicating terminal settlement.

### Verified

- Phase 12: smoke-10m events.hash before: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Phase 12: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Phase 12: trading-smoke events.hash before: bdcbe2d321eea3e4ff814e91434f5ffb8ab84963cea1237c2f453500f5093e54
- Phase 12: trading-smoke events.hash after: bdcbe2d321eea3e4ff814e91434f5ffb8ab84963cea1237c2f453500f5093e54
- `pumpgrok run --mode live --once` exits 3. The smoke-10m hash above was measured from a temp cwd on `bot-02-risk/phase-12-event-runtime` at `66246aa`.

## [Unreleased] - v4 Phase 13: curve truth, live market data and recorder

### Added

- Token-first curve layout (49/166 byte accounts) behind an allowlist price gate; statuses stay ASSUMED.
- Datafeed package (ticks, watch set, mint book, bus bridge), fail-closed LivePriceSource, graduation and marks loop, PumpPortal/logs feed with a 30/10s limiter and readonly allowlist, sealed recorder datasets with gaps and torn-line recovery.

### Verified

- Phase 13: smoke-10m events.hash before: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Phase 13: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Phase 13: trading-smoke events.hash before: bdcbe2d321eea3e4ff814e91434f5ffb8ab84963cea1237c2f453500f5093e54
- Phase 13: trading-smoke events.hash after: bdcbe2d321eea3e4ff814e91434f5ffb8ab84963cea1237c2f453500f5093e54
- Phase 13: probe outcome ASSUMED with the exact probe error; no VERIFIED flip without a human reviewed_by.
- Phase 13: paper fee default v1; fee model v2 selectable (builder fee, first-buy ATA, priority cap).
- `pumpgrok run --mode live --once` still exits 3; no contracts/ file changed.

## [Unreleased] - v4 Phase 11: engineering foundation and quality

### Changed

- The two replay hash pins are in tests: smoke-10m in `tests/replay/test_replay_hash_pin.py` and the trading `smoke` hash with its full row dump in `tests/replay/test_trading_smoke_pin.py`, both backed by `tests/fixtures/replay/pins/trading_smoke.json` and `trading_smoke_rows.json`.
- The seat receipt glob tracks every v4 receipt at `.receipts/bot-0*/v4-p*.json`, and no PR-number waiver remains in the gates.
- The dev tooling is locked, the soak test is marked slow and kept out of the default path, and a branch coverage floor is enforced through `pyproject.toml` `fail_under`. The CI check job runs the coverage floor. A CycloneDX SBOM is built as a CI artifact, and the compose services run with read-only roots, a tmpfs `/tmp`, all capabilities dropped and no-new-privileges.
- The C901, PLR0912 and PLR0915 complexity ratchet is selected against a recorded baseline. Property tests cover integer money, reducer ordering and replay determinism. An opt-in mutation-smoke make target covers risk and execution math. A guard fails on oversized successor functions and on new plain swallows.
- Hotspots are split behind characterization tests that pass on the old and the split code: `RiskEngine._evaluate` into rule stages, the `cli/backtest` verb and `Settings` into modules, `supervisor/seat_task.py` into `seat_restart` and `seat_relay`, and the paper adapter sell, batch, confirm, buy and marks functions. Every replay hash is unchanged.
- The jupiter quote `except` and the rug `except` clauses narrow to typed errors, so an unexpected exception now propagates. The desk-gateway seat id is narrowed before `_authenticate`, so mypy passes with no behaviour change.
- The v4 milestone planning files are adopted.

### Verified

- Phase 11: smoke-10m events.hash before: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Phase 11: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Phase 11: trading-smoke events.hash before: bdcbe2d321eea3e4ff814e91434f5ffb8ab84963cea1237c2f453500f5093e54
- Phase 11: trading-smoke events.hash after: bdcbe2d321eea3e4ff814e91434f5ffb8ab84963cea1237c2f453500f5093e54
- The trading smoke hash moves only in plan 15-01, so Phase 11 holds it at the v4-base value.

## [Unreleased] - v3 Phase 21: DOC-03 documentation accuracy

### Fixed

- DOC-03 (phase 21): both marketplace manifests (`.claude-plugin/marketplace.json`, `.grok-plugin/marketplace.json`) carry version `0.1.0` (was `1.0.0`) and describe a "Ten-seat" desk (was "Eight-role"). `tests/docs/test_doc_consistency.py` checks all six plugin manifests against the package version and rejects "Eight-role" in any plugin description.
- DOC-03 (phase 21): `ARCHITECTURE.md` no longer names the absent `ticket_helper.py` and `paper_sim.py`; ticket IDs come from `pumpgrok ticket next` and paper fills from `pumpgrok run --mode paper`. `vendor/grokbot-pumpfun/` is described as absent from this checkout and formerly vendored (see `docs/VENDOR_PIN.md`). "eight persistent Bots" becomes "ten seats". The seat table lists SIGNAL and JOURNAL. `scout pipeline --candidates` is recorded as not implemented (exit 5). The `/workspace/trading-desk` path becomes `$HOME/trading-desk`, the default in `scripts/hermes-bootstrap.sh`.
- DOC-03 (phase 21): `SETUP.md` counts 10 role files, lists all ten Bots in the desk record and receipt, checks `src/pumpgrok/tools` (the root `tools/` path it listed does not exist), and uses `~/trading-desk` in place of `/workspace/trading-desk`.
- DOC-03 (phase 21): `README.md` no longer describes the vendored engine as present, and no longer says `pumpgrok paper` logs fills; `pumpgrok run --mode paper` drives the paper adapter and `pumpgrok paper buy|sell` refuse until the curve reader is verified.
- DOC-03 (phase 21): `SETUP.md` and `README.md` list `pumpgrok ticket next --help` in their tool checks. The bare `pumpgrok ticket next` allocates a ticket id and writes a row to the paper ledger, so it is not a read-only check and is no longer listed as one.
- DOC-03 (phase 21): `docs/VENDOR_PIN.md` no longer tells the reader to copy `config.example.yaml`. That file belonged to the vendored tree and is absent from this checkout.
- DOC-03 (phase 21, round 2): `README.md` no longer calls the CLI or setup "read-only". It states what is written: `ticket next` and `create` append a row to the paper ledger `var/ledger.sqlite`, and setup writes local folders and files. "No keys, no real trades" is kept.
- DOC-03 (phase 21, round 2): `ARCHITECTURE.md` no longer calls the CLIs "read-only" and names the local files they write under `var/`. The data-flow diagram drops the retired vendor engine, the `trades.jsonl` node and the unimplemented scout pipeline node, with their edges, because the vendor tree is absent and `pumpgrok scout pipeline` exits 5.
- DOC-03 (phase 21, round 2): `SETUP.md` replaces "Setup is read-only" with the local folders and files setup writes (the repository clone in section 1 and `~/trading-desk` in sections 3 and 10).
- DOC-01 (phase 21, round 2): `CLAUDE.md` replaces stale line ranges (`_run` at lines 57-67 and 68-83, and `replay_runtime.py:222`) with symbol names verified in the code, and cites the live-mode preconditions in `src/pumpgrok/execution/live/live_gate.py`.

## [Unreleased] - v3 Phase 20: LIV-01 live adapter import path

### Fixed

- LIV-01 (phase 20): `pumpgrok.execution.live` no longer re-exports `LiveAdapterStub`, so importing the CLI, backtest or promotion modules no longer loads `pumpgrok.execution.live.live_adapter`. The import-graph guard follows parent package `__init__` edges, and a fresh-interpreter test proves the path is closed (tests/safety/test_cli_import_no_live_adapter.py). The replay hash b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d is unchanged.

## [Unreleased] - Desk built-ins: platform, wallet allowlist, notional cap, scheduled promotion

### Added

- `[platform]` (`PlatformSettings`): chain solana, venue pumpfun-bonding-curve, execution paper, quote-only Jupiter Swap V2. It declares what the desk trades on. It selects no endpoint and changes no mode.
- `[wallet] allowlist` (`WalletSettings`): public keys only. Each entry must be base58 and decode to exactly 32 bytes. It ships empty. A secret-key-length value is refused, and the value is never echoed.
- `[live] notional_cap_lamports` (`LiveSettings`): integer lamports, default 1 SOL, valid in (0, 1 SOL]. Live gate rows 5 and 6 now read the allowlist and the cap. Row 5 stays unmet while the allowlist is empty, so live stays refused. The refusal header counts the unmet rows: 8 of 9 with the default cap.
- Scheduled promotion (`upgrade/scheduled.py`, `cli/promotion.py`, `upgrade/space.py`): a bounded search over the space the owner declares in `src/pumpgrok/config/upgrade_space.toml` (at most 20 candidates, inside `upgrade_bounds.toml`). The winner goes through the existing promotion gate and is applied only at autonomous-paper. The declared space ships empty, so the check is skipped until the owner lists candidates. Checks run at most once per `PROMOTION_CHECK_INTERVAL_S` (3600 s) on the injected clock. The cadence is stored in ledger meta.

### Changed

- The refusal tests parse each line by regex and check the header count against the unmet rows, instead of pinning the old "9 of 9" header.
- `docs/RISK_POLICY.md` and `docs/TOOL_CATALOG.md` name `live.notional_cap_lamports`. `docs/LIVE_READINESS.md` and `docs/runbooks/go_live.md` state the allowlist and cap reasons.

### Known limitations

- The serve tick runs a promotion search synchronously, so a long search holds the tick until it returns.
- The cadence meta row is written after each interval even when the check is skipped.
- The weekly report builds the live gate without settings, so it shows rows 5 and 6 unmet.

### Verified

- Phase built-ins: smoke-10m events.hash before: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Phase built-ins: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- `make lint`, `make typecheck`, `make test`, `./scripts/check.sh`, both generator checks and the schema check exit 0. `run --mode live --once` exits 3.
- Desk built-ins: smoke-10m events.hash before: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Desk built-ins: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- The rebased branch is re-verified by the full gate set before its PR is opened.

## [Unreleased] - v3 follow-up: restore fails closed

### Changed

- `restore_active_set` refuses a caller that is not a `human:` or `gate:` writer.
- `restore_active_set` refuses a prior hash with no valid stored content; both refusals happen before any ledger row is written.

### Verified

- v3 follow-up restore: smoke-10m events.hash before: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- v3 follow-up restore: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d

## [Unreleased] - v3 follow-up: live positions valued at cost until marked

### Changed

- An open position is valued at its fill cost until its first mark, so buys no longer read as a loss in the live equity, drawdown and daily-loss halt; the backtest and live ledger now use the same rule.
- Known limit: a buy that adds to a position which already has a mark still reads its cost as a loss until the next mark. Fixing it changes the buy-fill path and the close pricing gate (`execution/paper_adapter/marks.py`), so it is not in this change.

### Verified

- v3 follow-up live: smoke-10m events.hash before: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- v3 follow-up live: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- The four regression tests in tests/ledger/test_fill_valued_at_cost.py fail on origin/main (a phantom loss of 2 percent of equity per default-size unmarked buy) and pass with this change.

## [Unreleased] - v3 follow-up: provider record in STATE.md, fails closed

### Changed

- The paid-RPC provider is recorded in .planning/STATE.md as `paid_rpc_provider: none` (no provider) or as a provider name.
- The environment variable PUMPGROK_PAID_RPC_PROVIDER is no longer read.
- A missing, unreadable, absent, duplicated or empty record counts as recorded, so BLIND stays KILL.
- The image carries .planning/STATE.md.

### Verified

- v3 follow-up provider record: smoke-10m events.hash before: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- v3 follow-up provider record: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Image built from this tree: /app/.planning holds only STATE.md, readable by the runtime user; the decision is recorded=False from /app and recorded=True from another directory; starting with PUMPGROK_PAID_RPC_PROVIDER set aborts with unknown setting.

## [Unreleased] - v3 follow-up: one identity, one valuation, constitution bytes

### Changed

- Parameter-set identity: `param_set_hash` is the normalized CandidateParams content hash, the value the search winner, promotion gate, evidence and active-set ledger carry. Whitespace and key order no longer change it. Every run id changes once, because the identity input changed. `--params` files with keys outside CandidateParams, or float leaves, are refused with a usage error.
- Selection valuation: the search objective uses the report's rule (cash plus open positions at mark, else at cost basis) from `backtest/equity.py`, which the report also calls. A buy-and-hold candidate is no longer scored as a loss in selection, so search scores and winners can change.
- Search input: the promotion search runs over `promotion.canonical_space`, one entry per content hash in hash order. A repeated declaration counts as one trial, and a score tie goes to the lowest content hash instead of the earlier declared entry. The declared-space identity value is unchanged, and run ids hash that identity with code_version, so this change alters no run id; candidates.json bytes change for declarations not already in hash order.
- Constitution wording: clause 10 quotes now match the amendment bytes (ASCII double quotes, en dash U+2013 kept) in the prompt core, the generated agent files, RISK_POLICY, ROSTER and the browser-ops skill. The frozen oracle test takes its clause 10 authority from `.planning/AMENDMENT-2026-10-25.md`.

## [Unreleased] - v3 Phase 10: live readiness, kept disabled

### Added

- LIV-01 refusal proof: `pumpgrok run --mode live --once` exits 3 with all nine preconditions in R21 order on stderr (tests/safety/test_live_refusal_lists_nine.py).
- LIV-01 empty-registry proof: build_adapter returns a PaperAdapter only; no live adapter symbol or registry entry is exported (tests/safety/test_no_live_adapter_registered.py).
- LIV-01 import-graph proof: no transitive import path from the backtest, paper-adapter, upgrade, supervisor, or CLI roots reaches the live adapter module (tests/safety/test_import_graph_no_live.py).
- LIV-02 overlay-disabled proof: every overlay under src/pumpgrok/config/overlays ships with live disabled (tests/safety/test_live_disabled_overlays.py).
- LIV-02 deferred record: docs/LIVE_READINESS.md records the custody model, the venue, the legal review, and the nine-precondition evidence, each with owner human and status deferred. The desk stays paper-only and claims no measured readiness.

### Verified

- Phase 10: smoke-10m events.hash before: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Phase 10: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- No task in this phase changed replay bytes: the record and all phase proofs are docs and safety tests only, with no product code change.

## [Unreleased] - v3 Phase 9: bounded paper self-upgrade

### Added

- UPG-01 adds content-hashed parameter sets within version-controlled bounds (src/pumpgrok/config/upgrade_bounds.toml). An out-of-bounds value fails with a typed error and is never clamped.
- UPG-02 gates every promotion in fixed order: bounds, trial limits, autonomy level, holdout, then the Phase 8 divergence check. The first failure is the typed reason.
- UPG-03 records each active-set change as a ConfigChanged row with evidence under var/upgrade/promotions/, and restores the exact prior set in one operation.
- UPG-04 escalates an ineligible candidate through the existing Escalation channel with a decision request. It never writes an active-set row.
- UPG-02 adds `evaluate_candidate`, a gate that checks in fixed order: bounds, trial limits, autonomy level, holdout, then the Phase 8 divergence check. The first failure is the typed reason. `record_promotion` does not require `promotion_eligible` or check `blocks_promotion`, so gate enforcement is by convention.
- UPG-03 adds `record_promotion`, which writes an evidence manifest under var/upgrade/promotions/ and refuses different evidence at the same hash without recording anything. `record_active_set` accepts any `by` value, needs no gate verdict and writes a ConfigChanged row with no evidence file. `restore_active_set` writes the prior hash back as a new ConfigChanged row; it does not check the caller and does not verify stored content for that hash.
- UPG-04 escalates an ineligible candidate through the existing Escalation channel with a decision request. `escalate_candidate` is a library function with tests; no production code calls it, so it runs only when a caller invokes it. It never writes an active-set row.
- UPG-05 treats BLIND on SAFE-4 and SAFE-8 as advisory while no paid RPC provider is recorded (PUMPGROK_PAID_RPC_PROVIDER). Setting the provider restores the KILL contract.
- UPG-06 applies the owner-approved constitution amendment of 2026-10-25 to the rules, the desk skill, the agent prompts and the risk policy, with a frozen oracle test. The risk seat alone carries the amended clause 3.

### Verified

- Phase 9: smoke-10m events.hash before: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Phase 9: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Correction after merge (2026-10-27): the UPG-02 and UPG-03 wording above implied operator-path gating, evidence for active-set changes and a verified restore; promotion, rollback, escalation and active-set record/restore are library-only in this milestone, with no production caller and no operator verb.

## [Unreleased] - v3 Phase 8: backtest and paper evaluation

### Added

- BT-01 adds the backtest run manifest holding the whole-dataset digest, seed, FilterSettings hash, parameter-set hash and code version, with the run id derived from that manifest.
- BT-02 exposes per-fill price, venue fee, network cost, latency, filled fraction and outcome on replay results.
- BT-03 reserves the final 20 percent of a dataset time window as holdout, never used for tuning, with walk-forward folds over the pre-holdout region and named split identifiers.
- BT-04 records every parameter trial; a search above 20 trials is flagged ineligible for promotion and above 50 trials is rejected with a typed error.
- BT-05 bounds metrics to return, maximum drawdown from a running peak, a Sharpe-style ratio with annualization stated in code, win rate, trade count, exposure and turnover, with no expected-return language.
- BT-06 adds the pumpgrok backtest verb running a parameter set over a recorded dataset with the holdout, printing a byte-identical deterministic report.
- BT-07 replaces the engine grid search with the holdout-aware harness as the single search engine.
- PAP-01 shares one result schema between backtest results and paper ledger trades over the same window.
- PAP-02 checks divergence on the 2 percentage point absolute return gap and 0.5 Sharpe gap defaults, alerting and blocking promotion on breach.
- PAP-03 verifies autonomous paper end to end on the recorded smoke and smoke-10m datasets at the human-set autonomous-paper level, with manual-ticket never running an upgrade and no backtest-to-live path.

### Verified

- Phase 8: smoke-10m events.hash before: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Phase 8: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Phase 8 correction: the first harness scored candidates with a hash digest. It was replaced before the phase closed: candidates now rank by net realized lamports from replayed fills, and the report shows measured fees, slippage and metrics. Per-fill fields are held in memory only, so the replay ledger bytes and the hash are unchanged.

## [Unreleased] - v3 Phase 7: documentation upgrade

### Changed

- DOC-01 adds the CLAUDE.md codebase map at the repository root.
- DOC-02 trims AGENTS.md to its rules, with the offline verify script scripts/verify_doc_commands.sh.
- DOC-03 corrects README, ARCHITECTURE, SETUP, the replay skill and the four plugin manifests (version 0.1.0) to match the code, with docs/VENDOR_PIN.md recording the retired oracle.
- DOC-04 banners historical design records, with consistency and banner tests under tests/docs.

### Verified

- Phase 7: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d

## [Unreleased] - v3 Phase 6: integrity closure

### Changed

- Money crosses module boundaries as integer lamports or base units; Decimal is used only for ratios. Ledger export writes exact decimal strings (INT-01).
- Missing or corrupt state fails closed with CorruptState instead of defaulting to zero, and a seat whose genesis equity is unreadable latches at construction (INT-02).
- The daily-loss halt uses integer arithmetic; a non-positive start equity fails the check instead of reading as zero loss (INT-03).
- One SOL-to-lamports conversion lives in core/units.py. The live gate takes now from its caller and reads no wall clock (INT-04, INT-06).
- Randomness is confined to the approval-id and binding-key roots, enforced by the static guard. Production id and RNG factories take an explicit seed; DEFAULT_SEED stays in replay code (INT-05).
- Long paper-adapter and replay-cycle functions are split into stage functions with unchanged behaviour (INT-08).
- Trailing-stop peaks are restored from the ledger after a serve restart, through existing event types only (INT-09).
- scripts/probe_curve_layout.py is a read-only curve layout probe. LAYOUT_STATUS stays ASSUMED, so entries stay fail-closed (INT-10). The probe ran with no account configured and made no RPC call.

### Verified

- The WR-07 replay ledger cleanup and the partial-sell venue fee scaling (INT-07) were already on main; regression tests were added.
- Phase 6: smoke-10m events.hash before: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d
- Phase 6: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d

### Review: Omega CI runner migration (commits 5b5d6a1, 9772655)

- Every job moved from GitHub-hosted runners to the self-hosted pool [self-hosted, linux, x64, omega-ci]. This reverses the earlier stance that self-hosted runners are not used, so it is a policy change and needs owner sign-off.
- Fork pull requests are skipped on every job, so fork code never reaches the pool. Same-repository branches do run on it, so the trust boundary is who can push a branch.
- Trivy moved from the SHA-pinned aquasecurity/trivy-action to the binary baked into the runner image. The binary is not version-pinned in the workflow, and its vulnerability database is fetched on every run.
- Ephemerality of pool runners is not verified in this repository. Job-to-job state on a persistent runner is a risk until it is confirmed.
- ci/tests/test_security_workflows.py no longer forbids self-hosted runners. Its Trivy severity, exit-code and ignore-unfixed assertions remain.

### Owner closure (2026-10-26)

- Phase 6 closes with two owner-approved deviations (PROJECT V3-5; approved_by human:SomeRandmGuyy).
- Criterion 17: G-1 (170 foreign-owned paths) and G-2 are waived in CI for the Phase 6 pull request only, through a PR-number condition in .github/workflows/gates.yml. run_all.py still exits 1 locally on G-1.
- Criterion 16: the phase pull request is ready for review, not draft. It merges to main through ultrathink-ship after CI is green and Greptile reaches 5/5 with no open threads.
- The 2026-10-25 re-own decision is superseded. The paths stay foreign-owned until a follow-up change, and the waiver stays on main until a cleanup change removes it.

### Review fixes (PR 16, Greptile round 1)

- Paper ledger: the genesis equity is written once, when a paper ledger is first opened by a CLI verb or the composition root. A ledger with events but no genesis now fails closed with CorruptState instead of taking the configured budget as its base.
- Active sets: recording stores the overrides under their content hash in the operator ledger. Paper runs and the checkpoint verdict apply the restored filter and exits. The candidate type moved to backtest/candidate.py to break an import cycle; evaluate re-exports it.
- Backtests: a candidate hash equals its ParamSet hash, so the gate accepts real search winners. Net scoring counts each fee once (recorded cash changes minus refused-attempt fees). Folds are cut on distinct timestamps and raise ValueError when there are too few. The holdout is replayed once per backtest. Identical backtests cannot run at once (run-directory lock). Float parameters are a usage error (exit 1).
- Backtest identity: the report identifies the evaluated filter, exits, risk budget and limits. Backtests evaluate the desk-default risk budget and limits, not the operator's configured overlay; that is recorded as a decision.
- Promotion evidence: a second record with different content at the same candidate hash raises PromotionEvidenceConflict. The manifest is created with an exclusive open.
- Startup: PUMPGROK_PAID_RPC_PROVIDER is a registered non-setting name.
- Docs and checks: the CLAUDE.md codebase map names current modules; verify_doc_commands.sh rejects shell operators before execution; the curve probe records VERIFIED only for the expected program owner and account discriminator; the analyzer SOL conversion uses core.units.
- Tests: the import-graph check walks child modules; the autonomy e2e test checks the policy gate directly.
- Round 2: the holdout and the paper window share one end rule (the next float after the last holdout ledger row, including settling orders), so both sides count the same fills. The report's window_end_utc is that last holdout row. An empty holdout ledger is a ConfigError.
- Round 2: promotion evidence is published by a hard link from a complete temporary file in the same directory, so a reader never sees a partial manifest. Manifests are created with owner-only mode (0600).

Follow-ups, not changed in this cycle: default-genesis fallbacks remain in execution/paper_adapter (_fold_state), ledger/reconcile (_genesis) and a supervisor docstring; the replay runtime still fixes autonomy to autonomous-paper; a forced-close fill uses a placeholder decision id until core/adapter.py accepts an empty decision id; the CI waiver is removed by a cleanup change after the merge.

## [Unreleased] - Audit fixes

### Fixed

- Escalation payloads keep the bound seat and source; caller keys cannot override them.
- The key-bearing guard covers api_key, apikey, secret and password; endpoints must use TLS.
- camelCase secret names and full PEM private key blocks are masked in logs.
- A kill-switch re-engagement after a clear writes its own set row; flatten continues past
  per-position failures and logs the cause through the redacted logger.
- A restart-exhausted seat stays latched when the ledger is unreadable.
- RPC curve prices are refused per snapshot source; exposure cost basis follows partial sells.
- Equity uses one SOL-to-lamports rule (ROUND_HALF_UP) across scheduler, engine and read tools.
- A corrupt reputation book leaves a durable degraded marker; the book is loaded at startup.
- NetworkBlocked cannot be swallowed by broad except clauses in tests.
- An exit latch restored from the ledger re-appends its HaltSet before any seat runs; every cycle
  retries it until it lands.
- The RPC entry gate refuses buys only; a stop-loss sell is not refused as ASSUMED-layout data.
- A failed degraded-marker write refuses startup instead of starting with a healthy empty book.
- A kill-switch observation that races a human clear is dropped instead of re-engaging the switch.
- Buys are refused desk-wide while the EXIT seat is latched, even before its HaltSet lands.

## [Unreleased] - Operator surface fixes

### Fixed

- Live confirmation expiry is recorded in UTC; naive, past and out-of-range expiries are refused.
- --day and --week are validated as dates.
- Notify errors never echo webhook URLs; a failed console or alert-file write no longer blocks
  network sinks.
- The gateway logs at the configured level, applies request timeouts, compares bearer tokens as
  bytes, and returns a parse error for deeply nested JSON.
- Hermes scripts: verify-isolation reports failures, bootstrap dry-run writes nothing, and the cron
  installer refuses unreadable or blank prompts before creating any job.
- The go-live quick start computes a future expiry; the live-confirm test pins the CLI clock.

## [Unreleased] - Gate trust hardening

### Fixed

- Gate jobs replace ci/gates and restore ownership.yaml from the base ref; gate scripts run with
  python3 -P. Scanner jobs restore only the settings files, so PR-added ci/security source is scanned.
- Scanner settings come from the base ref; push scans take their base from the event and fall back
  to a broader scan when the base is unreachable.
- check_rollback matches case-insensitively and recognises --mode=live.

## [Unreleased] - Phase 1: Foundation (2026-10-21)

### Added

- `uv_build` src-layout package `pumpgrok` (Python 3.12) with a committed `uv.lock`; `uv sync --frozen`
  is the install path.
- Layered settings with startup guards: profile overlays (`dev`, `paper`, `live`), an operator
  overlay via `PUMPGROK_CONFIG`, refusal of unknown `PUMPGROK_*` names, forbidden key-like names
  and key-bearing values, and mode resolution `--mode` > `PUMPGROK_MODE` > TOML.
- Hash-chained append-only ledger with a verify step, and a deterministic replay clock, seeded RNG
  and fixture loader that checks every listed digest before any ledger file exists.
- Replay paper cycle: `pumpgrok run --mode paper --once --replay <dir>` judges each fixture tick as
  a candidate carrying its recorded evidence, appends the verdict `JournalNote`, lets the sniper seat
  place granted BUYs through `exec.place` (risk and PaperAdapter approve or veto), verifies the chain
  and exits 0. Only seats with an `exec.place` grant trade. Kill-switch flatten closes open replay
  positions through PaperAdapter. Exit rules (stop-loss 30%, take-profit 120%, trailing stop 35%,
  max hold 3600 s; `config/settings.py` `ExitsSettings`) run each replay and serve cycle through the
  ported `PositionWatcher`; a fired rule sells through the exit seat's `exec.place` with
  `exit_reason` set, and only the exit seat may send one.
- `pumpgrok doctor`: subsystem health report. Exit 0 whenever settings are valid.
- Redacted JSON logs with correlation IDs carried in context variables.
- Tool and registry core (`core/`), including the `ToolRegistry` invariants and the live-write refusal.
- Gates G-1..G-7 under `ci/gates/` with self-tests, `ci/gates/run_all.py`, the gate workflows and
  pre-commit hook.
- Ownership manifest `ownership.yaml`, ten seat roster and tool rosters, and the generated event
  schemas under `contracts/events/`.
- Multi-stage container image: `python:3.12-slim` build and runtime stages, `uv` 0.13.4, non-root
  user, `PUMPGROK_PROFILE=paper`, the smoke replay fixture, a `pumpgrok doctor` healthcheck,
  `SIGTERM` stop signal, and the replay as its default command.
- `docker-compose.yml`: a one-shot `pumpgrok` service with no restart policy, optional `.env`
  injection, loopback port binding, json-file logging and a 512M memory limit.
- Documentation in programming-desk shape: `AGENTS.md`, `SECURITY.md`, `docs/quality-gates.md`,
  `docs/desk-operating-model.md`, `docs/cross-bot-protocol.md`, `docs/VENDOR_PIN.md`.

### Changed

- `scripts/check.sh` no longer checks vendor paths. The vendor pin is checked through
  `docs/VENDOR_PIN.md`, the emoji scan covers `.planning/**`, and a placeholder-organisation check
  allows the organisation placeholder only in the five manifest and setup files that still carry it
  until STRUCT-007.
- Planning reports use ASCII status words in place of symbol glyphs.

### Removed

- Six tracked `*.pyc` build artifacts under `tests/` and `tools/` are untracked.
- `issues/tissue.json`, a legacy file with no inbound references.

## Phase 2: Restructure (2026-10-21)

### Added

- Vendor engine ported into `src/pumpgrok/engine/` (analyzer, monitor, pipeline,
  scoring, exits, watcher, reputation, tune, alerts, models) with
  characterization tests pinning vendor behaviour during the move.
- Read-only tool namespaces under `src/pumpgrok/tools/` (agents, desk, exec,
  journal, market, notify, onchain, portfolio, risk, safety, social).
- CLI verbs exposing the ported engine and tool flows through `pumpgrok`.
- Rewritten skills with `bots` and `gates` frontmatter on every skill directory.

### Changed

- Vendor code is consumed through the ported modules; root `tools/` stays as the
  oracle until the census empties at the end of Phase 5.

## Phase 3: Tools and Skills (2026-10-21)

### Added

- Dotted, typed tool layer with least-privilege manifests and tool rosters
  under `contracts/tool-rosters/`.
- Desk gateway projecting tools to seats with side-effect budgets.
- Twelve new skills, bringing the set to 35; every skill carries `bots` and
  `gates` frontmatter (STRUCT-007 invariant).
- Event and tool contracts under `contracts/events/` and `contracts/README.md`.

### Changed

- Money stays integer lamports and base units across the new layers; no `float`
  money fields outside the exempted vendor-parity engine code (TOOL-008).

## Phase 4: Paper Trading and Autonomy (2026-10-22)

### Added

- Curve-faithful paper fills via the paper adapter (`getTokenLargestAccounts`
  holder path, Jupiter Swap V2 order quotes, bonding-curve price derivation).
- Risk engine with limits, breaker set, and kill switch; deterministic replay
  (seeded RNG, fixture digests, read-only seat cycles) and the supervised
  ten-seat loop under `src/pumpgrok/supervisor/`.
- Daily and weekly ledger-backed reports (`pumpgrok report --daily/--weekly`).
- Live refusal: `pumpgrok run --mode live` exits 3 with nine ordered R21
  precondition lines; human-only `pumpgrok live confirm` records the
  HMAC-signed confirmation without changing the effective mode.

### Removed

- `vendor/grokbot-pumpfun/` retired; the ported modules are the implementation
  of record.

## Phase 5: Hardening (in progress)

### Added

- Nine operator runbooks under `docs/runbooks/` (setup, engine, start/stop,
  kill switch, breaker reset, outage, rollback, reading reports, go-live).
- Machine-checked doc contracts: `tests/docs/test_runbook_commands.py`
  (fenced-bash allowlist) and `tests/docs/test_changelog_phases.py`
  (Phase 1-5 heading coverage).
- `AGENTS.md` rules index pointing cloud agents at the normative rule files.

### Changed

- `docs/runbooks/setup.md` rewritten: runtime state under `./var/`, no
  workspace-oracle claims, environment copy described in prose.
