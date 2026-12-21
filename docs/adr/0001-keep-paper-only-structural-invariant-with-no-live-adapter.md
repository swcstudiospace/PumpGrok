# ADR-0001. Keep paper-only structural invariant with no live adapter

> Status: superseded in part. Written under the project's former name PumpGrok. The owner lifted the paper-only constraint for v4 on 2026-11-17 (D-9 in [.planning/amendment-decisions-2026-11-17.md](../../.planning/amendment-decisions-2026-11-17.md)), and the closed live registry now holds one adapter, `signer` ([src/pumpgrok/execution/live/registry.py](../../src/pumpgrok/execution/live/registry.py)). What still holds: `pumpgrok run --mode live` exits 3 until all nine live-gate preconditions are met ([docs/LIVE_READINESS.md](../LIVE_READINESS.md), `tests/safety/test_no_backtest_to_live_path.py`).

- **Status:** accepted
- **Date:** 2026-11-20
- **Deciders:** A03
- **Task:** T1482-arch

## Context and Problem Statement

NFR-C1 and US-022 require zero fund-moving paths; AC-019, AC-022, AC-030 verify refusal, adapter scan and secret scan

## Decision Drivers

Compliance NFR-C1 is non-negotiable; fail-closed on uncertain state; no keys in repo

## Considered Options

- Convention-only paper mode
- Separate live package

## Decision Outcome

Chosen option: "Paper-only is structural: adapter registry registers 0 live adapters, live mode exits 3, 0 key material resolves outside the live stub".

### Positive Consequences

- Paper-only holds structurally: adapter-scan (AC-022) and secret-scan (AC-030) stay green with 0 changes to the invariant.

### Negative Consequences

- Live trading cannot be enabled without a new L3 ADR, migration plan and A10 co-sign; no live adapter code is shipped to remove.

## Consequences

Live execution stays impossible in this release; any future live enablement needs a new L3 ADR and A10 co-sign
