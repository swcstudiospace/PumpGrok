# Live rollback runbook

Operator rollback procedures for a live-armed desk. A live-armed desk never exists in this release -- the live gate refuses every live start (see `docs/runbooks/go_live.md`) -- so every procedure below is written for the desk that could exist after the R21 amendment, and every step is human-executed. No step arms, re-arms, or bypasses a check, and no step clears anything automatically.

## Clearing each stop state by hand

Every clearing step needs `--by human:<name>`. A seat id is never accepted as the clearer. Clearing one stop never clears another: a halt, a kill file, an open breaker, and a strategy kill are four separate latches with four separate clears.

- Halt verdict: clear only after the cause is resolved. Verify with `pumpgrok doctor` that the underlying fault is gone, then clear through the verb that recorded it. A clear with the fault still present re-latches on the next poll.
- Kill file (`pumpgrok killswitch`): `clear` appends a `KillSwitchCleared` record plus a human approval, and releases the halt. `clear` is refused while the kill source is still set; remove the source first, then clear. The switch stays set through every flatten attempt -- exit 6 never clears it, and the desk stays halted to new buys until a human clears.
- Open breaker: clear only after the breaker condition (drawdown, feed health) reads healthy again. Confirm on `pumpgrok report --daily` before clearing; a premature clear trips the breaker again on the next evaluation.
- Strategy kill: clear per strategy id with a `killswitch_clear` approval consumed in the same batch as the clear row, so one approval clears one kill once (see `src/pumpgrok/risk/strategy_kill.py`). Desk-wide state is untouched by a strategy clear.

After every clear, re-run the refusing command and confirm the latch is gone before resuming. If the latch returns, stop: the cause is still present.

## The tx-failed on-chain latch (human-clear only)

The 18-05 mirror owns this latch: a failed on-chain send latches a human-clear halt. Nothing auto-clears it, and the desk never retries the frame (UNKNOWN is never retried; frame-id dedup refuses a manual resend of the same frame).

Exact human steps:

1. Inspect the SIGNED row in the signer store for the failed frame. Confirm the row exists (fsync precedes every send) and note the frame id and the chain verdict.
2. Confirm chain state independently: check whether the transaction landed (confirmed on chain despite the reported failure) or not. If it landed, the position is real -- reconcile the book to chain before anything else.
3. Resolve the book through the explicit restart-recovery step below. Do not send a compensating frame by hand.
4. Only when the book matches chain and the failure cause is understood, clear the halt with `--by human:<name>`, stating the frame id and the chain verdict in the reason.
5. If the cause is not understood, keep the halt set and escalate. A halted desk that holds no new positions is the safe state.

## Restart recovery in operator terms (explicit trigger only)

Recovery resolves non-terminal orders from chain on explicit trigger or restart via the 18-05 reconcile module (`src/pumpgrok/execution/live/reconcile.py`). It never runs on a timer, never polls, and never fires from clock advancement: the desk invokes resolution once per explicit operator trigger with an injected chain snapshot plus store handles.

What the operator runs, and what proves convergence:

1. Trigger recovery explicitly (the desk entry is `trigger_restart_recovery` in `src/pumpgrok/supervisor/live_paper.py`, reachable only on explicit operator trigger, never at build). No other action starts recovery -- advancing the clock, restarting the desk, or re-polling the feed does not.
2. The module matches each non-terminal order against its SIGNED row by signature. A match resolves to the chain verdict; unmatched chain activity resolves to quarantine/unknown-never-send, never to an authorised send.
3. Convergence proof: re-invoking recovery is idempotent -- a SIGNED-but-unconfirmed row resumes to the same verdict on re-invocation. The operator confirms convergence when a second trigger changes nothing.
4. Restart with a SIGNED-but-unconfirmed row resumes to the same verdict, never to a fresh send. Frame-id dedup makes a duplicate send impossible even across restarts.

## Exit carve-out note (RSK-09)

Rollback never strands an open position. Exit and flatten sells of held positions proceed under a latched halt, a set kill switch, an open breaker, an expired arm, and with no arm record ever. If the book is not flat, run `pumpgrok killswitch flatten --reason "..."` first and confirm `pumpgrok report --daily` shows `none open` before clearing stops. See `docs/runbooks/kill_switch.md` for the flatten exit codes.

## References

- Go-live gate order: `docs/runbooks/go_live.md`
- Signer single-send and UNKNOWN handling: `docs/runbooks/signer.md`
- Kill switch and flatten: `docs/runbooks/kill_switch.md`
- Reconcile module: `src/pumpgrok/execution/live/reconcile.py` (18-05)
- Dormant wiring: `src/pumpgrok/supervisor/live_paper.py` (`trigger_restart_recovery`)
- Strategy kills: `src/pumpgrok/risk/strategy_kill.py`
