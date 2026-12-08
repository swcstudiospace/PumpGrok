# PumpMuse v5 Milestone Audit

**Date:** 2026-12-08 · **Audited head:** `1de4e556` (merge of PR #201) on `main`
**Programme:** PumpMuse v5 (Linear SPE-41335; phase parents SPE-41336 to SPE-41340)
**This audit:** SPE-41359 (Phase 5, SPE-41340). It supersedes the status claims in
`.planning/STATE.md` / `.planning/state.json` as reconciled 2026-11-30 at
`053fd57b`; that reconciliation is preserved in git history.

Paper-only invariant holds throughout: `pumpgrok run --mode live` exits 3 on the
audited head (verified 2026-12-08 in the SPE-41358 worktree receipt: 7 of 9
preconditions unmet, no transaction attempted). No agent arms, extends or widens
an arm record.

## Phase status (v5)

| Phase | Linear | Status at audited head |
|---|---|---|
| 0 Reconcile & baseline | SPE-41335 / SPE-41341-41343 | Complete. Reconciliation landed (commit `ce0ff353` era, PR #174 planning); live-adapter Slices 1-3 landed as PR #173. |
| 1 Live-data paper desk online | SPE-41336 / SPE-41344-41347 | Complete as a build; the 4-week paper run is IN PROGRESS (started 2026-12-02/03, runs to about 2026-12-30). Live-serve ledger at audit time: 12,490 events, 2026-12-02T21:26Z to 2026-12-08T11:33Z, 95 positions opened / 95 closed, 190 fills (read read-only, sqlite mode=ro). |
| 2 Backtest & self-improvement loop | SPE-41337 / SPE-41348-41350 | In progress. Dataset `live-20261203-08` sealed (220,920 ticks); BT-11 gap policy landed (PRs #193, #194, #195, #197); baseline backtest completes with zero trades because recorded ticks lacked candidate metadata; recorder metadata fix landed (PRs #200, #201) and was production-verified (158/158 post-restart ticks carry full metadata). Next: seal dataset 2 from post-fix tape and run the first real baseline + candidate cycle. |
| 3 Live-path completion (Phase 18 remainder) | SPE-41338 / SPE-41351-41354 | Pending / in flight at audit time. Gate stays closed; `run --mode live` exits 3. |
| 4 Sizing, wallet & go-live readiness | SPE-41339 / SPE-41355-41357 | Pending HITL gates. The $20-increment decision, wallet/arm runbook and promotion-gate evaluation are Phase 4 items and are NOT decided by this audit. Paper-only exemptions PR #192 (daily-loss) and PR #196 (drawdown) apply to the paper overlay only and MUST be removed before any live trading. |
| 5 Observability & milestone audit (Phase 19) | SPE-41340 / SPE-41358-41359 | This audit + SPE-41358. See the Phase 19 trace below. |

## Phase 19 trace (v4 plans 19-01 to 19-09)

All nine plans are landed on main; the two gaps recorded in
`.planning/phases/19-observability-docs-hardening-audit/19-SUMMARY.md`
(2026-11-22, "PASS with recorded gaps") are now closed:

| Plan | Subject | Evidence on main |
|---|---|---|
| 19-01 | Doctor v4 read-only sections (OBS-01) | `19-01-SUMMARY.md`; doctor v4 tests (`tests/test_doctor_v4.py`) |
| 19-02 | health.json event/strategy/promotion sections (OBS-02) | `19-02-SUMMARY.md`; `tests/desk/test_health_event_sections.py` |
| 19-03 | Alert rules naming only registry metrics (OBS-03) | `docs/observability/alerts.yaml`; `19-03-SUMMARY.md` |
| 19-04 | Hosted runtime core (HOST-01..08) | PRs #148/#149; `19-04-SUMMARY.md` |
| 19-05 | Nightly event-mode soak (OBS-06) | `19-05-SUMMARY.md`; soak guard PR #172 |
| 19-06 | Hosted runtime edge (HOST-09..16) | PR #156 (HOST-06 follow-up line); `19-06-SUMMARY.md` |
| 19-07 | v4 docs, runbooks, skills (OBS-04) | PR #158; `19-07-SUMMARY.md` in `.planning/phases/19-observability-docs-hardening-audit/` |
| 19-08 | Waiver removal (PRC-08) | CLOSED: PR #169 merged 2026-11-29 (human-authorized, merged last per plan). The 2026-11-22 "DEFERRED" summary is superseded by this merge. |
| 19-09 | Closeout + milestone audit (OBS-05, PRC-06) | PR #166 (Phase 19 CHANGELOG hash pairs); `.planning/milestones/v4-MILESTONE-AUDIT.md` traces 191/191 requirement ids |

Phase 18 CHANGELOG hash-pair lines, recorded in 2026-11-22 as "owed by journal",
are present in `CHANGELOG.md` (PR #165, `bot-09-journal/phase-18-changelog`):
Phase 18 smoke-10m and trading-smoke before/after pairs, both equal.

## PR inventory since the 2026-11-30 reconciliation (PRs #173-#201)

- Live-adapter + planning: #173 (live-adapter slices), #174 (PumpMuse planning).
- OD-04 live-data paper trading series: #175 (live feed fix), #176 (live-serve WS),
  #177 (paper entry admission), #178 (live paper trading root), #179 (live price
  entry), #180 (PaperAdapter entries), #181 (live-serve trading), #182 (canonical
  spot price), #183 (serve trading fixes).
- Serve resilience / observability fixes: #184 (WS recovery), #185 (tick ordering),
  #186 (live-obs capacity bounds), #187 (durable blind last-good), #188 (blind
  flatten), #189 (serve subscribe retry).
- Risk/halt correctness: #190 (daily trade-cap rollover), #191 (halt day rollover),
  #192 (paper-only daily-loss exemption), #196 (paper-only drawdown exemption).
- Phase 2 gap policy + evaluation: #193 (gap-policy runner), #194 (gap flatten
  adapter), #195 (gap-policy replay drive), #197 (gap policy in evaluation),
  #198 (self-hosted guard transition, CI).
- Phase 2 metadata evidence: #200 (metadata_uri credited as filter evidence),
  #201 (recorder persists token metadata evidence).

No CHANGELOG hash-pair movement is claimed by this audit: the v5 PRs above are
recorded in the `[Unreleased]` v5 section of `CHANGELOG.md` (journal seat).

## Paper record (observability, SPE-41358)

Before SPE-41358, `pumpgrok report` read only the canonical
`var/ledger.sqlite` (3 events: operator configuration), so the accumulated
live-serve paper record could not be reported on from the repo at all.
SPE-41358 adds `report --ledger PATH` (default unchanged, ledger opened
read-only). Verified against the live-serve ledger (read-only) on 2026-12-08:

- Daily 2026-12-08: 61 trades, 31 closed, realised PnL -0.300826753 SOL,
  equity 9.683787380 SOL, exit 0.
- Weekly 2026-12-07 to 2026-12-13: 106 trades, 53 closed, realised PnL
  -0.918135710 SOL, exit 0.

The operator dashboard Space remains an operator-facing display; it is not a
repo deliverable and is not traced here.

## Promotion-gate position (recorded, not decided)

Promotion thresholds (`promotion_thresholds.toml`: >=14 days paper, >=50 closed
trades, profit factor >=1.2, drawdown <=0.15) are NOT met at audit time: the
paper window is at day ~6 of 28 and realised PnL is negative. Evaluation is a
Phase 4 HITL item (SPE-41357); this audit records the position only.

## Carried items (explicit, not complete)

- Phase 2: dataset 2 + first real baseline/candidate cycle (SPE-41349/41350).
- Phase 3: SPE-41351-41354 remainder; gate stays closed throughout.
- Phase 4: SPE-41355-41357 HITL gates; paper halt exemptions (PRs #192/#196)
  must be removed before any live trading.
- v4 MILESTONES.md still carries the premature "v4 Shipped: 2026-11-22" line;
  v4 is not shipped as a milestone -- phases 18/19 remainder is owned by this
  v5 programme, per the 2026-11-30 reconciliation. This audit does not rewrite
  the archived v2/v3/v4 milestone files.
