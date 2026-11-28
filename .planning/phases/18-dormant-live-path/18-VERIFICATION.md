# Phase 18 verification (shell — orchestrator runs acceptance after commit and merge)

Plan 18-10 verifies ONLY non-amendment-gated state plus the closeout record.
Run each command verbatim on the merged head; compare with the receipt
(`.receipts/bot-00-chief/v4-p18-10-closeout.json`).

## Acceptance

- [ ] `uv run pumpgrok run --mode live --once; test $? -eq 3` exits 0
      (criterion 9 leg 1; rows 1, 2, 7 unmet, every overlay ships live disabled).
- [ ] `uv run pytest -q tests/safety/test_live_refusal_lists_nine.py` exits 0
      (criterion 9 leg 2).
- [ ] Overlay loop exits 0 (criterion 9 leg 3).
- [ ] `uv run pytest -q tests/safety/test_no_signing_outside_live_stub.py tests/test_doctor_probes.py`
      exits 0 and `! grep -rnE '^(from|import) (solders|solana)|sendTransaction|Keypair' src/pumpgrok`
      exits 0 (criterion 14 desk half).
- [ ] `tests/live/test_shadow.py` exits 0 IF paused 18-06 landed, else DEFERRED
      with `tests/live/` absence in the receipt (criterion 15).
- [ ] `tests/live/test_stage_mirror.py tests/live/test_tx_failed_onchain_latch.py`
      exit 0 IF paused 18-08 landed, else DEFERRED (criterion 16).
- [ ] `test -f docs/runbooks/go_live.md` exits 0 with human-only arming named;
      `signer.md` / `live_rollback.md` DEFERRED while paused plans wait.
- [ ] Criterion 20 legs exit 0 on the `1dffa784…` baseline; trading-smoke pair
      equal (HARD STOP on movement).
- [ ] Criterion 1 legs recorded: lint/typecheck/check/paper-smoke exit 0;
  `make test` exit 2 with all tests passing but TOTAL coverage 89.24% < 89.9% floor (pre-existing on main).

## Verdict (orchestrator fills)

- PENDING.
