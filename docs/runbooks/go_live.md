# Go-live runbook

The live gate and the human confirmation record. In a fresh checkout every live start is refused: the gate checks nine preconditions and seven of them are unmet by default (see docs/LIVE_READINESS.md, section 4, for the gate's output). This runbook documents the gate order, not a recommendation to trade live.

## Quick start

```bash
pumpgrok run --mode live --once --replay tests/fixtures/replay/smoke
pumpgrok live confirm --by human:operator --notional-cap 1 --expires "$(uv run python -c 'from datetime import UTC, datetime, timedelta; print((datetime.now(UTC) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"))')"
```

The first command exits 3 and prints one refusal line per unmet precondition, in R21 order. The second records a human live-gate confirmation bound to the config hash; it needs `PUMPGROK_CONFIRMATION_KEY` in the environment and never changes the effective mode. Recording a confirmation satisfies precondition 7 only; the gate stays closed while any other precondition is unmet.

## The nine preconditions (code ids, R21 order)

The gate evaluates `PRECONDITION_IDS` from `src/pumpgrok/execution/live/live_gate.py` in this order:

1. `mode_live` -- effective mode is live AND `[live] enabled` is true.
2. `live_enable_env` -- `PUMPGROK_LIVE_ENABLE` is set to 1.
3. `min_paper_days` -- at least 14 elapsed UTC days of source=paper ledger events (replay rows refuse both metrics).
4. `performance_thresholds` -- closed count (>= 50), profit factor (>= 1.2), and drawdown (<= 0.15) on paper rows within limits.
5. `wallet_allowlist` -- `[wallet] allowlist` must hold at least one public key (base58, 32 bytes); it is empty by default.
6. `notional_cap` -- `[live] notional_cap_lamports` must satisfy 0 < cap <= 1 SOL (defaults to 1 SOL, so this row holds unless the operator narrows it).
7. `confirmation_record` -- a fresh `var/live_confirmation.json` whose HMAC verifies with `PUMPGROK_CONFIRMATION_KEY` and whose body matches the config hash and has not expired. Unmet when the file is missing or the key is not available to the gate.
8. `adapter_registered` -- a live adapter is registered through the closed registry. The registry holds exactly `signer` (`src/pumpgrok/execution/live/registry.py`), so this row is met.
9. `no_active_stop` -- halt, kill switch and breaker state are all readable from the ledger and clear (`src/pumpgrok/ledger/stop_state.py`). Unmet when no ledger store is configured or any stop is active.

In a fresh checkout only preconditions 6 and 8 hold, so the gate stays closed. Preconditions 1 and 2 keep the posture explicit: every overlay ships `[live] enabled = false`, and the environment flag defaults off.

## Exit carve-out (RSK-09)

A closed gate refuses new buys; it never strands an open position. Exit and flatten sells of held positions proceed under a latched halt, a set kill switch, an open breaker, and an expired arm -- and with no arm record ever. The exit path is `pumpgrok killswitch flatten --reason "..."` (see `docs/runbooks/kill_switch.md`); rollback of open positions never waits on the gate.

## Rules that apply to go-live

- `live confirm` is human-only: `--by` must be `human:<name>` (a seat id is refused), and `--notional-cap` must satisfy 0 < cap <= 1.
- `--expires` must be a future ISO-8601 UTC timestamp (offset or `Z`, never naive). A stale record fails precondition 7 even if everything else holds.
- The record is HMAC-bound to the config hash with the operator-held `PUMPGROK_CONFIRMATION_KEY`. Changing any setting invalidates the record; re-confirm after every config change.
- Live trading stays off until all nine preconditions hold and a human has created an arm record. A green-looking subset of preconditions is still a refusal while any line stays unmet.
- Keep `[live] enabled = false` in every overlay. Flipping it without the R21 amendment changes nothing the gate reads.

## References

- Gate implementation: `src/pumpgrok/execution/live/live_gate.py`
- Confirmation verb: `src/pumpgrok/cli/verbs_ops.py` (`_live_confirm`)
- Overlays: `src/pumpgrok/config/overlays/`
- Exit path: `docs/runbooks/kill_switch.md`
- Key custody and live refusal: `SECURITY.md`
- Risk boundary: `docs/RISK_POLICY.md`
