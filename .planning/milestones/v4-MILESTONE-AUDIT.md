---
status: tech_debt
verdict_date: "2026-11-28"
tree: "7094a60c (main, Phase 19 wave-1 merged)"
ci: "Phase 19 wave-1 merges #141-#156 on main (19-01..19-06 lanes); orchestrator re-verifies gates post-merge"
requirements_traced: 191
requirements_mapped: 157
gaps:
  - id: G1
    truth: "Phase 18 dormant live path (desk-signer, live gate rows, allowlist, owner amendment PR, closeout)"
    responsible: "Phase 18 amendment-wait plans 18-03/04/05/06/08/09 — UNMERGED; merge only after owner-approved 18-07 PR (HUMAN GATE). 18-10 executing, 18-11 planned."
    reason: "Expected amendment gate: live path stays paper-only until owner approves the constitution amendment. Amendment-wait Phase 18 requirements recorded below as PENDING/BLOCKED, never passed."
  - id: G2
    truth: "PRC-08 waiver landing (19-08 approved landing)"
    responsible: "Phase 19 plan 19-08 — human-gated; waiver already absent from gates.yml, landing pending owner approval"
    reason: "Owner-accepted tech_debt: condition verified green (grep exit 1), approval not given. Recorded as BLOCKED below, never passed."
  - id: G3
    truth: "CHANGELOG Phase 18 hash-pair lines + Phase 19 closeout pairs"
    responsible: "Journal seat via Phase 18 plan 18-11 (blocked on G1) and Phase 19 plan 19-09 (pending, gated on owner hash-literal confirmation D19-4)"
    reason: "Journal-owned; no Phase 18 lines exist yet. PRC-06 recorded as PENDING below, never passed."
---

# v4 Milestone Audit (OBS-05, D-10)

Tech-debt verdict (owner-accepted G1/G2/G3 carried). Every v4 requirement id from REQUIREMENTS.md (191 ids, criterion 8 loop) traced below with concrete evidence. An id without merged evidence is recorded PENDING/BLOCKED with its HITL ref, never waved through.

- Phases 11, 12, 13, 14, 15, 16, 17, 19 (wave-1 lanes 19-01..19-06) have merged code + gate evidence on main.
- Phase 18 amendment-wait plans (18-03/04/05/06/08/09) are UNMERGED; 18-07 is the HUMAN GATE owner PR; 18-10 executing; 18-11 planned — G1 below. 21 Phase-18 requirements (RSK-04/06/09, LIV-03..20, PRC-07, plus Phase 17 Partial remainders) are PENDING/BLOCKED.
- PRC-08 (19-08) is human-gated — G2 below (BLOCKED). Waiver already absent; landing awaits owner approval; 19-06 sequence guard merged.
- PRC-06 (19-09 journal closeout) is PENDING — G3 below. Hash literal subject to owner confirmation (D19-4).

## Criteria under audit (ROADMAP.md Phase 19, verbatim)

- Criterion 8 (OBS-05): `test -f .planning/milestones/v4-MILESTONE-AUDIT.md` exits 0 and `for r in $(grep -oE '^- \[.\] [A-Z]+-[0-9]+' .planning/REQUIREMENTS.md | grep -oE '[A-Z]+-[0-9]+'); do grep -q $r .planning/milestones/v4-MILESTONE-AUDIT.md || exit 1; done` exits 0; every requirement id appears in the audit with evidence.
- Criterion 5 (OBS-04): `./scripts/verify_doc_commands.sh` exits 0, `./scripts/check.sh` exits 0, `uv run pytest -q tests/test_skill_manifests.py` exits 0 and `grep -qE 'event mode|wake_mode' README.md SETUP.md CLAUDE.md` exits 0; docs describe v4 and every command in them runs.
- Criterion 10 (OBS-05): `uv run pytest -q tests/safety` exits 0 and `uv run pumpgrok run --mode live --once; test $? -eq 3` exits 0; live is still refused on the final tree.

## Per-phase verdicts (merged evidence on main)

| Phase | Verdict | Evidence |
|-------|---------|----------|
| 11 Engineering foundation and quality | passed | 11/11 plans; merged PR #55 |
| 12 Event runtime core | passed | 12/12 must-haves; merged PR #63; re-verified PR #132 (merged 2026-11-21) |
| 13 Curve truth, live market data and recorder | complete | 13-01..13-07 SUMMARYs; 13-07 gate evidence (lint/type exit 0, replay smoke exit 0, live exit 3, pins `b69c2959…`/`bdcbe2d3…`, contracts untouched); 13-05 human-verify deferred (both literals ASSUMED — honest, no fabricated VERIFIED) |
| 14 Event-driven desk and Grok gateway | complete | 14-01..14-09 SUMMARYs; 14-09 close: CHANGELOG pairs present, live exit 3, contracts untouched |
| 15 Strategy framework and multi-strategy paper | verified | `15-VERIFICATION.md` (15-07 chief-owned record) |
| 16 Backtest v2 and autonomous evaluation | verified | `16-VERIFICATION.md` + `16-SUMMARY.md` (runnable SCs, pins hold, live exit 3) |
| 17 Risk hardening and promotion lifecycle | passed (Partial remainders in G1) | `17-VERIFICATION.md` status passed; criterion 1 DEFERRED TO DEPLOYMENT (D17-2) |
| 18 Dormant live path, amendment-gated | G1 — amendment-wait plans UNMERGED | 18-01/18-02/18-10/18-11 PLANs + 18-10 closeout shell (PENDING); 18-03..18-09 paused on 18-07 HUMAN GATE; no code (`services/desk-signer/` absent) |
| 19 Observability, docs, hardening and milestone audit | PASS wave-1 lanes; G2/G3 carried | 19-01 merged 4d203584, 19-02 fa44c49b, 19-03 9c282f94, 19-04 d590db8e/860296b9/cd4242be/54207bf3/7094a60c, 19-05 e821693c, 19-06 a188dfc0, HOST-06 follow-up 9c617071; 19-07 this audit; 19-08 human-gated (G2); 19-09 pending (G3) |

## CI evidence (main)

- Phase 19 wave-1 PRs #141–#146, #148–#156 merged (#147 closed superseded by seat split #150–#152); each lane carries a human:SomeRandmGuyy receipt under `.receipts/`.
- Gates re-run by the orchestrator post-merge (19-07/19-09 verify on the merged head).

## Live-still-refused proof (criterion 10, T2)

- Command (orchestrator receipt on the audited tree): `uv run pumpgrok run --mode live --once; test $? -eq 3` — observed exit 3 on tree `7094a60c` (2026-11-28). Gate output: `LIVE GATE: refusing to start in mode=live. 8 of 9 preconditions unmet` (only row 6 notional cap met; rows 1, 2, 7 unmet, every overlay ships live disabled).
- Suite pointer: `uv run pytest -q tests/safety` — observed exit 0, 290 tests collected, all pass (incl. `test_live_refusal_lists_nine.py`, `test_no_grok_in_exit_risk.py`, `test_no_signing_outside_live_stub.py`, `test_risk_choke_point.py`).
- Arm note: the human arm procedure (docs/runbooks `go_live.md`, human-only arming) remains the only step toward live; no agent arms, extends or widens an arm record.
- Subagents executed no live mode beyond this recorded receipt row; the proof above is the orchestrator-grade run on the audited tree.

## Docs-lane proof (criterion 5, OBS-04)

- `./scripts/verify_doc_commands.sh` — observed exit 0 (`pass=2 skip=9 fail=0`) on `7094a60c` (2026-11-28).
- `./scripts/check.sh` — observed exit 0 (35 skills, 10 agents, 640 markdown files checked).
- `uv run pytest -q tests/test_skill_manifests.py` — observed exit 0, 148 tests collected, all pass.
- `grep -qE 'event mode|wake_mode' README.md SETUP.md CLAUDE.md` — observed exit 0.
- Lane evidence: 19-04 receipts `v4-p19-04d-docs-core.json`, `v4-p19-04d-docs-risk.json`, `v4-p19-04d-market-data-skill.json`, `v4-p19-04-runbooks.json`, `v4-p19-04-replay-skill.json` (all exit 0, human:SomeRandmGuyy).

## Requirement trace

- INT-01: PASS (Integrity closure) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- INT-02: PASS (Integrity closure) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- INT-03: PASS (Integrity closure) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- INT-04: PASS (Integrity closure) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- INT-05: PASS (Integrity closure) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- INT-06: PASS (Integrity closure) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- INT-07: PASS (Integrity closure) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- INT-08: PASS (Integrity closure) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- INT-09: PASS (Integrity closure) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- INT-10: PASS (Integrity closure) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- DOC-01: PASS (Documentation upgrade) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- DOC-02: PASS (Documentation upgrade) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- DOC-03: PASS (Documentation upgrade) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- DOC-04: PASS (Documentation upgrade) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- BT-01: PASS (Backtest and paper evaluation) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- BT-02: PASS (Backtest and paper evaluation) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- BT-03: PASS (Backtest and paper evaluation) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- BT-04: PASS (Backtest and paper evaluation) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- BT-05: PASS (Backtest and paper evaluation) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- BT-06: PASS (Backtest and paper evaluation) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- BT-07: PASS (Backtest and paper evaluation) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- PAP-01: PASS (Backtest and paper evaluation) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- PAP-02: PASS (Backtest and paper evaluation) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- PAP-03: PASS (Backtest and paper evaluation) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- UPG-01: PASS (Bounded paper self-upgrade) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- UPG-02: PASS (Bounded paper self-upgrade) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- UPG-03: PASS (Bounded paper self-upgrade) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- UPG-04: PASS (Bounded paper self-upgrade) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- UPG-05: PASS (Bounded paper self-upgrade) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- UPG-06: PASS (Bounded paper self-upgrade) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- LIV-01: PASS (Live readiness, kept disabled) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- LIV-02: PASS (Live readiness, kept disabled) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- PRC-01: PASS (Integrity closure) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- PRC-02: PASS (Integrity closure) — merged code + gate evidence per phase close record — no Check line in REQUIREMENTS.md; evidence is the phase close record cited
- EVT-01: PASS (Event runtime core) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/events/test_models.py`
- EVT-02: PASS (Event runtime core) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/events/test_bus_backpressure.py`
- EVT-03: PASS (Event runtime core) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/events/test_bus_lanes.py`
- EVT-04: PASS (Event runtime core) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/events/test_bus_dedup_coalesce.py`
- EVT-05: PASS (Event runtime core) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/events/test_bus_retry_dlq.py tests/cli/test_events_cli.py`
- EVT-06: PASS (Event runtime core) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/events/test_handler_idempotency.py`
- EVT-07: PASS (Event runtime core) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/events/test_bus_shutdown.py`
- EVT-08: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/replay/test_event_drain_parity.py && ! uv run pytest tests/replay/test_event_drain_parity.py -rs | grep -q SKIPPED`
- EVT-09: PASS (Event runtime core) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/events/test_sources.py tests/degradation/test_event_source_faults.py`
- EVT-10: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/desk/test_event_wake.py tests/supervisor/test_scheduler.py`
- EVT-12: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/events/test_idle_zero_grok.py && uv run python ci/gates/check_idle_grok.py`
- EVT-13: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/desk/test_hermes_jobs_superseded.py tests/test_doctor_event_mode.py tests/cli/test_wake_mode.py`
- EVT-14: PASS (Event runtime core) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/events/test_models_v4_kinds.py tests/events/test_sources.py`
- GRK-01: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/grok/test_prefilter.py`
- GRK-02: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/grok/test_cache.py`
- GRK-03: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/grok/test_coalesce.py`
- GRK-04: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/grok/test_budget.py`
- GRK-05: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/grok/test_sanitize_injection.py tests/engine/test_gateway_agents.py`
- GRK-06: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/grok/test_fallback_ladder.py`
- GRK-07: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/safety/test_no_grok_in_exit_risk.py tests/degradation/test_grok_hang_exit.py`
- GRK-08: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/grok/test_replay_backend.py tests/replay/test_replay_determinism.py`
- GRK-09: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/engine/test_gateway_agents.py`
- GRK-10: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/supervisor/test_metrics.py tests/desk/test_metrics_events.py`
- GRK-11: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run python scripts/measure_grok_calls.py --dataset tests/fixtures/replay/evidence-50 --min-candidates 50 --max-ratio 0.2 && uv run python scripts/measure_grok_calls.py --dataset tests/fixtures/replay/soak-3d --max-ratio 0.2`
- ONB-01: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/onboarding/test_input_inventory.py`
- ONB-02: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `{ env -i PATH="$PATH" HOME="$HOME" uv run pumpgrok doctor --json --mode live >/dev/null; test $? -ne 0; } && uv run pytest -q tests/onboarding/test_doctor_json.py`
- ONB-03: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `{ env -i PATH="$PATH" HOME="$HOME" uv run pumpgrok run --mode paper --once >/dev/null 2>&1; test $? -ne 0; } && uv run pytest -q tests/onboarding/test_paper_start_gate.py`
- ONB-04: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/onboarding/test_access_approval.py`
- ONB-05: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/onboarding/test_no_secret_echo.py`
- ONB-06: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/onboarding/test_wallet_address.py`
- ONB-07: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/onboarding/test_paper_no_wallet.py`
- ONB-08: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/onboarding/test_rpc_choice.py`
- ONB-09: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/onboarding/test_grok_key_required.py`
- ONB-10: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/onboarding/test_hmac_forbidden.py`
- MKT-01: PASS (Curve truth, live market data and recorder) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/tools/onchain/test_curve_layout.py`
- MKT-02: PASS (Curve truth, live market data and recorder) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/tools/onchain/test_pump_events.py`
- MKT-03: PASS (Curve truth, live market data and recorder) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/tools/onchain/test_probe_record.py tests/desk/test_probe_pump_accounts.py`
- MKT-04: PASS (Curve truth, live market data and recorder) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/tools/onchain/test_price_gate.py`
- MKT-05: PASS (Curve truth, live market data and recorder) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/datafeed/test_watchset.py tests/datafeed/test_bridge.py`
- MKT-06: PASS (Curve truth, live market data and recorder) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/datafeed/test_feed.py`
- MKT-07: PASS (Curve truth, live market data and recorder) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/datafeed/test_price_source.py tests/datafeed/test_graduation.py`
- MKT-08: PASS (Curve truth, live market data and recorder) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/datafeed/test_marks.py`
- MKT-09: PASS (Strategy framework and multi-strategy paper) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/datafeed/test_readonly.py tests/desk/test_live_paper_root.py`
- MKT-10: PASS (Curve truth, live market data and recorder) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/tools/onchain/test_event_decode_status.py`
- REC-01: PASS (Curve truth, live market data and recorder) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/replay/test_live_recorder.py`
- REC-02: PASS (Curve truth, live market data and recorder) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/replay/test_live_recorder.py -k 'gap or torn'`
- REC-03: PASS (Backtest v2 and autonomous evaluation) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/cli/test_record.py`
- STR-01: PASS (Strategy framework and multi-strategy paper) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/strategies/test_base.py tests/strategies/test_registry.py tests/config/test_paper_event_overlay.py`
- STR-03: PASS (Strategy framework and multi-strategy paper) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/strategies/test_attribution.py tests/ledger/test_strategy_state.py tests/ledger/test_ticket_refs.py`
- STR-04: PASS (Strategy framework and multi-strategy paper) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/strategies`
- STR-05: PASS (Strategy framework and multi-strategy paper) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/strategies/test_no_llm.py`
- STR-06: PASS (Strategy framework and multi-strategy paper) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/upgrade/test_paramset_hash_stable.py tests/upgrade/test_paramset_strategy.py`
- BT-08: PASS (Backtest v2 and autonomous evaluation) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/backtest/test_metrics_v2.py`
- BT-09: PASS (Backtest v2 and autonomous evaluation) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/backtest/test_roundtrip.py`
- BT-10: PASS (Backtest v2 and autonomous evaluation) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/backtest/test_lookahead.py tests/backtest/test_grading.py`
- BT-11: PASS (Backtest v2 and autonomous evaluation) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/backtest/test_gaps.py`
- BT-12: PASS (Backtest v2 and autonomous evaluation) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/backtest/test_strategy_replay.py`
- BT-13: PASS (Backtest v2 and autonomous evaluation) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/backtest/test_scheduler.py`
- RSK-01: PARTIAL (Phase 17 landed; remainder G1) — 17-VERIFICATION.md status passed; Phase 18 remainder PENDING/BLOCKED amendment-wait (HITL 18-07) — Check `uv run pytest -q tests/risk/test_strategy_slice.py`
- RSK-02: PARTIAL (Phase 17 landed; remainder G1) — 17-VERIFICATION.md status passed; Phase 18 remainder PENDING/BLOCKED amendment-wait (HITL 18-07) — Check `uv run pytest -q tests/risk/test_strategy_kill.py`
- RSK-03: PARTIAL (Phase 17 landed; remainder G1) — 17-VERIFICATION.md status passed; Phase 18 remainder PENDING/BLOCKED amendment-wait (HITL 18-07) — Check `uv run pytest -q tests/risk/test_feed_health.py`
- RSK-04: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check states: defined in Phase 18
- RSK-05: PARTIAL (Phase 17 landed; remainder G1) — 17-VERIFICATION.md status passed; Phase 18 remainder PENDING/BLOCKED amendment-wait (HITL 18-07) — Check `uv run pytest -q tests/risk/test_entry_checks.py tests/execution/test_entry_gate_hook.py`
- RSK-06: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `uv run pytest -q tests/safety/test_risk_choke_point.py tests/safety/test_signer_only_bypass.py`
- RSK-08: PARTIAL (Phase 17 landed; remainder G1) — 17-VERIFICATION.md status passed; Phase 18 remainder PENDING/BLOCKED amendment-wait (HITL 18-07) — Check `uv run pytest -q tests/risk/test_step_rows_stable.py`
- RSK-09: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `uv run pytest -q tests/live/test_gate_exit_rows.py tests/live/test_exit_sells_autonomous_live.py`
- PRM-01: PARTIAL (Phase 17 landed; remainder G1) — 17-VERIFICATION.md status passed; Phase 18 remainder PENDING/BLOCKED amendment-wait (HITL 18-07) — Check `uv run pytest -q tests/promotion/test_stages.py`
- PRM-02: PARTIAL (Phase 17 landed; remainder G1) — 17-VERIFICATION.md status passed; Phase 18 remainder PENDING/BLOCKED amendment-wait (HITL 18-07) — Check `uv run pytest -q tests/promotion/test_thresholds.py`
- PRM-03: PARTIAL (Phase 17 landed; remainder G1) — 17-VERIFICATION.md status passed; Phase 18 remainder PENDING/BLOCKED amendment-wait (HITL 18-07) — Check `uv run pytest -q tests/promotion/test_gate_reuse.py tests/upgrade`
- PRM-04: PARTIAL (Phase 17 landed; remainder G1) — 17-VERIFICATION.md status passed; Phase 18 remainder PENDING/BLOCKED amendment-wait (HITL 18-07) — Check `uv run pytest -q tests/promotion/test_demotion.py`
- PRM-05: PARTIAL (Phase 17 landed; remainder G1) — 17-VERIFICATION.md status passed; Phase 18 remainder PENDING/BLOCKED amendment-wait (HITL 18-07) — Check `uv run pytest -q tests/promotion/test_no_timers.py tests/desk/test_live_paper_risk_wiring.py`
- PRM-06: PARTIAL (Phase 17 landed; remainder G1) — 17-VERIFICATION.md status passed; Phase 18 remainder PENDING/BLOCKED amendment-wait (HITL 18-07) — Check `uv run pytest -q tests/promotion/test_writer_discipline.py`
- LIV-03: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `uv run pytest -q tests/live/test_gate_rows56.py`
- LIV-04: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `uv run pytest -q tests/live/test_arm_record.py tests/config/test_live_settings_caps.py`
- LIV-05: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `uv run pytest -q tests/ledger/test_stop_state.py`
- LIV-06: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `uv run pytest -q tests/live/test_registry.py tests/execution/test_build_adapter_registry.py`
- LIV-07: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `{ uv run pumpgrok run --mode live --once; test $? -eq 3; } && uv run pytest -q tests/safety/test_live_refusal_lists_nine.py`
- LIV-08: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `cd services/desk-signer && uv run pytest -q && cd ../.. && uv run pytest -q tests/safety/test_signer_isolation.py`
- LIV-09: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `uv run pytest -q tests/live/test_single_send.py tests/core/test_signer_protocol.py`
- LIV-10: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `uv run pytest -q tests/live/test_reconcile.py tests/desk/test_live_wiring_dormant.py`
- LIV-11: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `uv run pytest -q tests/safety/test_no_signing_outside_live_stub.py tests/test_doctor_probes.py`
- LIV-12: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `uv run pytest -q tests/live/test_shadow.py`
- LIV-13: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `uv run pytest -q tests/safety`
- LIV-14: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `python3 ci/gates/check_contracts.py --base origin/main --change contracts/changes/v4-live-source.yaml`
- LIV-15: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `uv run pytest -q tests/live/test_autonomous_live.py`
- LIV-16: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `uv run pytest -q tests/safety/test_constitution_amendment_2026_10_28.py && python3 scripts/generate-templates.py --check`
- LIV-17: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `uv run pytest -q tests/live/test_arm_scope.py tests/live/test_arm_expiry_ceiling.py`
- LIV-18: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `cd services/desk-signer && uv run pytest -q tests/test_txpolicy_allowlist.py tests/test_blockhash_signer_owned.py tests/test_final_bytes_verify.py`
- LIV-19: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `uv run pytest -q tests/live/test_stage_mirror.py tests/live/test_reconcile.py tests/live/test_tx_failed_onchain_latch.py`
- LIV-20: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `uv run pytest -q tests/ledger/test_event_source_literal_sites.py`
- QLT-01: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/quality/test_fast_split.py && make -n test | grep -q 'not slow' && make -n test-soak | grep -q 'm slow'`
- QLT-02: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `make cov && grep -n 'fail_under' pyproject.toml`
- QLT-03: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run ruff check . && uv run pytest -q ci/tests/test_complexity_ratchet.py`
- QLT-04: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/quality/test_function_size.py`
- QLT-05: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/characterization tests/config/test_settings_surface_characterization.py tests/cli/test_backtest_verb_characterization.py tests/supervisor/test_seat_task_characterization.py`
- QLT-06: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/quality/test_no_plain_swallow.py tests/core/test_manifests_errors.py tests/test_doctor_errors.py tests/tools/onchain/test_onchain_errors.py tests/tools/market/test_jupiter_errors.py`
- QLT-07: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/property`
- QLT-08: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `make mutation-smoke && test -f docs/mutation-testing.md`
- QLT-09: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q ci/tests/test_sbom_step.py`
- QLT-10: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/safety/test_compose_hardening.py`
- HARD-01: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/hardening/test_scoring_knobs_refused.py`
- HARD-02: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/hardening/test_supervisor_excepts.py`
- HARD-03: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/hardening/test_layering_contracts.py`
- HARD-04: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/hardening/test_rollback_verb.py`
- HARD-05: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/hardening/test_no_orphan_modules.py`
- HARD-06: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/hardening/test_function_size_all_dirs.py`
- HARD-07: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/hardening/test_resume_buy_idempotent.py`
- HARD-08: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/hardening/test_baseline_chain.py`
- HARD-09: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/hardening/test_killswitch_unreadable.py`
- HARD-10: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/hardening/test_live_gate_rows.py`
- HARD-11: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/hardening/test_no_float_ratios.py`
- HARD-12: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/hardening/test_evaluate_halts_inconsistent.py`
- HARD-19: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/hardening/test_live_confirm_binding.py`
- HARD-24: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/hardening/test_receipt_check_containment.py`
- HARD-25: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/hardening/test_rpc_key_redaction.py`
- HARD-26: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/hardening/test_credentialed_endpoints.py`
- HARD-30: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q ci/tests/test_check_receipt_bypass.py`
- HARD-31: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q ci/tests/test_check_receipt_reexec.py`
- HARD-32: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q ci/tests/test_check_secrets_skips.py`
- HARD-33: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q ci/tests/test_gates_yml_no_mask.py`
- PRC-03: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/replay/test_replay_hash_pin.py tests/replay/test_trading_smoke_pin.py && uv run pumpgrok verify --fixture smoke-10m | grep -q 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700`
- PRC-04: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `! grep -nE 'pull_request\.number' .github/workflows/gates.yml && uv run pytest -q ci/tests/test_no_pr_waivers.py`
- PRC-05: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `grep -qF '!.receipts/bot-0*/v4-p*.json' .gitignore && uv run pytest -q ci/tests/test_security_workflows.py`
- PRC-06: PENDING (G-carry, 19-09 journal) — closes in bot-09-journal/phase-19-changelog after owner confirms hash literal (D19-4); pre-state: Phase 19 pairs unrecorded — Check `for p in 11 12 13; do grep -qF "Phase $p: smoke-10m events.hash after: b69c29593954129b52a8c9ab1cad390441b7b356dd482b8c7a4345bea55ad32d" CHANGELOG.md || exit 1; grep -qE "Phase $p: trading-smoke events.hash after: [0-9a-f]{64}" CHANGELOG.md || exit 1; done; for p in 14 15 16 17 18 19; do grep -qF "Phase $p: smoke-10m events.hash after: 1dffa78448f720b98a7fbb1c5f9a7c0e1959d7f24061c5e255ad56045ee18700" CHANGELOG.md || exit 1; grep -qE "Phase $p: trading-smoke events.hash after: [0-9a-f]{64}" CHANGELOG.md || exit 1; done`
- PRC-07: PENDING/BLOCKED (G1, Phase 18 amendment-wait) — plans 18-03/04/05/06/08/09 merge only after owner-approved 18-07 PR (HUMAN GATE); 18-10 executing (receipt .receipts/bot-00-chief/v4-p18-10-closeout.json, shell PENDING), 18-11 planned — Check `uv run pytest -q tests/safety/test_constitution_amendment_2026_10_28.py`
- PRC-08: BLOCKED (G2, 19-08 human-gated) — gates.yml carries no pull_request.number (grep exit 1, 2026-11-28); removal lands LAST in bot-02-risk/phase-19-waiver-removal after owner approval; 19-06 sequence guard merged a188dfc0 — Check `! grep -nE 'pull_request\.number' .github/workflows/gates.yml`
- PRC-09: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/replay/test_trading_smoke_pin.py`
- PRC-10: PASS (Engineering foundation and quality) — merged code + gate evidence per phase close record — Check `uv run pytest -q ci/tests/test_ci_covers_services.py ci/tests/test_idle_grok_gate.py`
- PRC-11: PASS (Event runtime core) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/config/test_v4_settings_skeleton.py`
- OBS-01: PASS (Phase 19) — 19-01 merged 4d203584; receipt .receipts/bot-02-risk/v4-p19-01-doctor.json (exit 0, human:SomeRandmGuyy) — Check `uv run pytest -q tests/test_doctor_v4.py`
- OBS-02: PASS (Phase 19) — 19-02 merged fa44c49b; receipt .receipts/bot-00-chief/v4-p19-02-health-metrics.json (exit 0, human:SomeRandmGuyy) — Check `uv run pytest -q tests/supervisor/test_metrics.py tests/desk/test_health_event_sections.py tests/desk/test_metrics_strategy.py`
- OBS-03: PASS (Phase 19) — 19-03 merged 9c282f94 + soak-receipt 4fbc0e04; receipts .receipts/bot-02-risk/v4-p19-03-alerts.json and v4-p19-03-soak.json (exit 0, human:SomeRandmGuyy) — Check `uv run pytest -q tests/docs/test_alert_rules.py`
- OBS-04: PASS (Phase 19) — 19-04 merged d590db8e/860296b9/cd4242be/54207bf3/7094a60c; receipts v4-p19-04d-docs-core.json, v4-p19-04d-docs-risk.json, v4-p19-04d-market-data-skill.json, v4-p19-04-runbooks.json, v4-p19-04-replay-skill.json (verify_doc_commands pass=2 skip=9 fail=0; check.sh 35 skills/636 files; manifests 148 passed) — Check `./scripts/verify_doc_commands.sh && ./scripts/check.sh`
- OBS-05: PASS (this audit, 19-07) — v4-MILESTONE-AUDIT.md covers all 191 ids (criterion 8 loop exit 0); live-exit-3 proof row below (criterion 10)
- OBS-06: PASS (Phase 19) — 19-06 merged a188dfc0; receipts .receipts/bot-02-risk/v4-p19-06-soak-waiver-sequence.json and v4-p19-03-soak.json (soak 1 passed, golden hash + transport_calls==0) — Check `PUMPGROK_REQUIRE_SOAK=1 uv run pytest -q -m slow tests/soak/test_soak_event_mode.py`
- OBS-07: PASS (Phase 16) — 16-VERIFICATION.md/SUMMARY.md — Check `uv run pytest -q tests/reporting/test_strategy_section.py`
- HOST-01: PASS (Phase 19) — 19-05 merged e821693c + HOST-06 follow-up 9c617071; receipt .receipts/bot-02-risk/v4-p19-05-hosted.json (exit 0, human:SomeRandmGuyy) + .receipts/bot-00-chief/v4-p19-h6-shutdown-exit.json (43+108 passed) — Check `uv run pytest -q tests/hosted/test_state_dir.py`
- HOST-02: PASS (Phase 19) — 19-05 merged e821693c + HOST-06 follow-up 9c617071; receipt .receipts/bot-02-risk/v4-p19-05-hosted.json (exit 0, human:SomeRandmGuyy) + .receipts/bot-00-chief/v4-p19-h6-shutdown-exit.json (43+108 passed) — Check `uv run pytest -q tests/hosted/test_compose_volume.py`
- HOST-03: PASS (Phase 19) — 19-05 merged e821693c + HOST-06 follow-up 9c617071; receipt .receipts/bot-02-risk/v4-p19-05-hosted.json (exit 0, human:SomeRandmGuyy) + .receipts/bot-00-chief/v4-p19-h6-shutdown-exit.json (43+108 passed) — Check `uv run pytest -q tests/hosted/test_health_probes.py`
- HOST-04: PASS (Phase 19) — 19-05 merged e821693c + HOST-06 follow-up 9c617071; receipt .receipts/bot-02-risk/v4-p19-05-hosted.json (exit 0, human:SomeRandmGuyy) + .receipts/bot-00-chief/v4-p19-h6-shutdown-exit.json (43+108 passed) — Check `uv run pytest -q tests/hosted/test_health_ledger_status.py`
- HOST-05: PASS (Phase 19) — 19-05 merged e821693c + HOST-06 follow-up 9c617071; receipt .receipts/bot-02-risk/v4-p19-05-hosted.json (exit 0, human:SomeRandmGuyy) + .receipts/bot-00-chief/v4-p19-h6-shutdown-exit.json (43+108 passed) — Check `uv run pytest -q tests/hosted/test_health_routes.py`
- HOST-06: PASS (Phase 19) — 19-05 merged e821693c + HOST-06 follow-up 9c617071; receipt .receipts/bot-02-risk/v4-p19-05-hosted.json (exit 0, human:SomeRandmGuyy) + .receipts/bot-00-chief/v4-p19-h6-shutdown-exit.json (43+108 passed) — Check `uv run pytest -q tests/hosted/test_shutdown_exit.py`
- HOST-07: PASS (Phase 19) — 19-05 merged e821693c + HOST-06 follow-up 9c617071; receipt .receipts/bot-02-risk/v4-p19-05-hosted.json (exit 0, human:SomeRandmGuyy) + .receipts/bot-00-chief/v4-p19-h6-shutdown-exit.json (43+108 passed) — Check `uv run pytest -q tests/hosted/test_ledger_backup_restore.py`
- HOST-08: PASS (Phase 19) — 19-05 merged e821693c + HOST-06 follow-up 9c617071; receipt .receipts/bot-02-risk/v4-p19-05-hosted.json (exit 0, human:SomeRandmGuyy) + .receipts/bot-00-chief/v4-p19-h6-shutdown-exit.json (43+108 passed) — Check `uv run pytest -q tests/hosted/test_log_config.py`
- HOST-09: PASS (Phase 19) — 19-05 merged e821693c + HOST-06 follow-up 9c617071; receipt .receipts/bot-02-risk/v4-p19-05-hosted.json (exit 0, human:SomeRandmGuyy) + .receipts/bot-00-chief/v4-p19-h6-shutdown-exit.json (43+108 passed) — Check `uv run pytest -q tests/hosted/test_gateway_bind.py`
- HOST-10: PASS (Phase 19) — 19-05 merged e821693c + HOST-06 follow-up 9c617071; receipt .receipts/bot-02-risk/v4-p19-05-hosted.json (exit 0, human:SomeRandmGuyy) + .receipts/bot-00-chief/v4-p19-h6-shutdown-exit.json (43+108 passed) — Check `uv run pytest -q tests/hosted/test_gateway_tokens.py`
- HOST-11: PASS (Phase 19) — 19-05 merged e821693c + HOST-06 follow-up 9c617071; receipt .receipts/bot-02-risk/v4-p19-05-hosted.json (exit 0, human:SomeRandmGuyy) + .receipts/bot-00-chief/v4-p19-h6-shutdown-exit.json (43+108 passed) — Check `uv run pytest -q tests/hosted/test_health_bind.py`
- HOST-12: PASS (Phase 19) — 19-05 merged e821693c + HOST-06 follow-up 9c617071; receipt .receipts/bot-02-risk/v4-p19-05-hosted.json (exit 0, human:SomeRandmGuyy) + .receipts/bot-00-chief/v4-p19-h6-shutdown-exit.json (43+108 passed) — Check `uv run pytest -q tests/hosted/test_health_read_timeout.py`
- HOST-13: PASS (Phase 19) — 19-05 merged e821693c + HOST-06 follow-up 9c617071; receipt .receipts/bot-02-risk/v4-p19-05-hosted.json (exit 0, human:SomeRandmGuyy) + .receipts/bot-00-chief/v4-p19-h6-shutdown-exit.json (43+108 passed) — Check `uv run pytest -q ci/tests/test_compose_docker_secrets.py`
- HOST-14: PASS (Phase 19) — 19-05 merged e821693c + HOST-06 follow-up 9c617071; receipt .receipts/bot-02-risk/v4-p19-05-hosted.json (exit 0, human:SomeRandmGuyy) + .receipts/bot-00-chief/v4-p19-h6-shutdown-exit.json (43+108 passed) — Check `uv run pytest -q ci/tests/test_image_digest_pins.py`
- HOST-15: PASS (Phase 19) — 19-05 merged e821693c + HOST-06 follow-up 9c617071; receipt .receipts/bot-02-risk/v4-p19-05-hosted.json (exit 0, human:SomeRandmGuyy) + .receipts/bot-00-chief/v4-p19-h6-shutdown-exit.json (43+108 passed) — Check `uv run pytest -q tests/hosted/test_replay_demo_label.py`
- HOST-16: PASS (Phase 19) — 19-05 merged e821693c + HOST-06 follow-up 9c617071; receipt .receipts/bot-02-risk/v4-p19-05-hosted.json (exit 0, human:SomeRandmGuyy) + .receipts/bot-00-chief/v4-p19-h6-shutdown-exit.json (43+108 passed) — Check `uv run pytest -q tests/hosted/test_compose_live_root.py`
- FEE-01: PASS (Strategy framework and multi-strategy paper) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/execution/test_fee_model_v2.py tests/config/test_paper_fees_default.py`
- RT-01: PASS (Event-driven desk and Grok gateway) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/desk/test_event_cycles.py tests/desk/test_event_cycles_aux.py`
- RT-02: PASS (Strategy framework and multi-strategy paper) — merged code + gate evidence per phase close record — Check `uv run pytest -q tests/desk/test_intent_router.py tests/desk/test_ticket_approval_allocation.py`
- RT-03: PARTIAL (Phase 17 landed; remainder G1) — 17-VERIFICATION.md status passed; Phase 18 remainder PENDING/BLOCKED amendment-wait (HITL 18-07) — Check `uv run pytest -q tests/desk/test_event_desk_e2e.py tests/desk/test_event_desk_idle.py`
- RT-04: PARTIAL (Phase 17 landed; remainder G1) — 17-VERIFICATION.md status passed; Phase 18 remainder PENDING/BLOCKED amendment-wait (HITL 18-07) — Check `uv run pytest -q tests/strategies/test_recovery.py tests/desk/test_restart_recovery.py tests/desk/test_restart_exit_deadlines.py`

## Gaps (carried, not dropped)

- G1 (Phase 18 amendment-wait, plans 18-03/04/05/06/08/09 UNMERGED): 21 requirements PENDING/BLOCKED above (RSK-04/06/09, LIV-03..20, PRC-07) + 13 Phase 17 Partial remainders (RSK-01/02/03/05/08, PRM-01..06, RT-03/04). Closes only via the owner-approved 18-07 PR (HUMAN GATE) then the amendment-wait merges; 18-10 executing, 18-11 planned. Owner carry decision: paper-only invariant holds (live exit 3 observed); no agent arms live.
- G2 (PRC-08, plan 19-08 human-gated): condition verified green — `! grep -nE 'pull_request\.number' .github/workflows/gates.yml` exits 0 (grep exit 1, 2026-11-28); removal + empty-set re-pin land LAST in `bot-02-risk/phase-19-waiver-removal` after owner approval (19-06 sequence guard merged a188dfc0). Owner carry decision pending approval.
- G3 (journal-owned CHANGELOG): no Phase 18 hash-pair lines (blocked on G1); Phase 19 pairs unrecorded (19-09 pending, D19-4 owner literal confirmation). PRC-06 PENDING. All other phases 11–17 and 19 wave-1 lanes pass the trace above.

## Final gate proof (19-07, audited tree 7094a60c, 2026-11-28)

- `./scripts/verify_doc_commands.sh` exit 0 (`pass=2 skip=9 fail=0`); `./scripts/check.sh` exit 0 (35 skills, 10 agents, 640 files); `uv run pytest -q tests/test_skill_manifests.py` exit 0 (148 passed); `grep -qE 'event mode|wake_mode' README.md SETUP.md CLAUDE.md` exit 0.
- `uv run pytest -q tests/safety` exit 0 (290 passed).
- `uv run pumpgrok run --mode live --once` exits 3 (8 of 9 preconditions unmet; only notional-cap row met).
- Hash literal of record: owner-amended baseline `1dffa784…` per D19-4 (top-of-file Phase 19 `b69c29…` lines are stale context, not evidence); 19-09 records pairs after owner confirmation.

## Verdict

`status: tech_debt` — owner-accepted G1/G2/G3 carried with HITL refs (18-07, 19-08, 19-09/D19-4). Criterion 8 loop green (191/191 ids with evidence rows, no id skipped, no evidence-free row); criteria 5 and 10 commands green with receipts recorded above. No code, workflow, or CHANGELOG file changed by this audit; replay pins untouched.
