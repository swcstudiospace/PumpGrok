# Signer runbook

Operator procedures for the segregated desk-signer service (`services/desk-signer/`, 18-04). The signer is the only process that ever holds key material; the desk holds no key and no signer import. In this release the service is dormant: it is never in the default run path, and live arming stays a human runbook step (see `docs/runbooks/go_live.md`), never a flag the service invents.

This runbook documents operation only. It redefines no policy: the instruction allowlist, the single-send contract, and the attestation handshake are owned by the service tree (`services/desk-signer/src/desk_signer/`). Where this runbook and the service disagree, the service wins and this runbook gets fixed.

## Posture: dormant by default

- The compose service is dormant and never starts with the desk. Starting it is an explicit operator action, and starting it arms nothing: the live gate (`src/pumpgrok/execution/live/live_gate.py`) still refuses every live start while any precondition is unmet.
- Keys live only in the signer process environment, never in desk config, overlays, or fixtures. There is no wallet key field anywhere in desk settings (`src/pumpgrok/config/settings.py`); only public keys appear in `[wallet] allowlist`.
- This runbook contains no key-handling steps. It never tells the operator to create, copy, place, or export a key. Key ceremony is outside this runbook's scope.

## Loopback IPC and attestation

- The signer binds loopback only. A non-loopback bind is refused by the service's own tests (`tests/test_ipc_nonce_attest.py` in the service tree).
- Every frame carries a nonce inside the service's replay window; a stale or reused nonce is refused before policy is consulted.
- The desk verifies attestation before sending frames: the socket attestation proves the operator is talking to the real signer process, not a stand-in. If attestation fails, the operator stops: no frames are sent, and the failure is logged where the refusal is logged (see below). There is no override flag.

## The single-send contract in operator terms

For each intended frame the operator sees this sequence in the signer's store:

1. The SIGNED row is fsynced to the store first. A frame with no SIGNED row is never sent.
2. At most one send attempt follows (`maxRetries` is 0). There is no retry loop in the signer or the desk.
3. UNKNOWN is never retried. An UNKNOWN chain verdict leaves the SIGNED row in place and latches a human-clear halt (see `docs/runbooks/live_rollback.md`); re-sending the same frame by hand is refused by frame-id dedup.

What the operator sees per outcome:

- Sent and confirmed: the SIGNED row plus the confirmation. Nothing further to do.
- Refused by the allowlist: the frame is dropped before signing, and the refusal is logged with the refusing instruction index and the policy rule that fired. The operator fixes the instruction or stands down; there is no bypass.
- UNKNOWN: SIGNED row present, no confirmation, halt latched. Follow the rollback runbook; do not resend.

## The instruction allowlist in operator terms

- The signer enforces an instruction-level transaction allowlist; the desk prechecks conformance but the signer decides. A frame carrying an instruction outside the allowlist is refused before signing.
- A refused frame looks like this in the log: the frame id, the offending instruction index, and the rule that fired. The SIGNED row is absent for that frame, which is how the operator confirms nothing was signed.
- The blockhash and the final transaction bytes are signer-owned and verified by the signer. The desk never supplies either.

## Limits and reconcile

- Every transfer must land on an address in `DESK_SIGNER_DESTINATIONS` or `DESK_SIGNER_WALLET_ATAS`. With both empty, every frame is refused.
- All frames signed in one UTC day may total at most 5 SOL, whatever their outcome. The total is read from the durable store, so a restart does not reset it.
- No port is published: the socket is reachable only from inside the signer container.
- Under compose, the `DESK_SIGNER_*` settings come from `./.secrets/desk-signer.env`, mounted as the `desk_signer_env` Docker secret; the file must exist before the signer starts.

Frames without a confirmed or failed row stay pending until an operator settles them from chain evidence. These commands need no key and send nothing:

```bash
docker compose run --rm desk-signer pending
docker compose run --rm desk-signer reconcile --confirmed REF
docker compose run --rm desk-signer reconcile --ref FRAME_ID=REF --failed REF
```

## Restart behavior

- The signer persists a high-water mark plus frame-id dedup across restarts. A restart replays nothing: frames already SIGNED are not re-signed, and confirmed frames are not resent.
- Restart recovery for orders (resolving non-terminal orders from chain on explicit trigger) is owned by the desk-side reconcile module (`src/pumpgrok/execution/live/reconcile.py`, 18-05), not by the signer. The signer's restart only restores its dedup state; order resolution is a separate explicit operator step (see `docs/runbooks/live_rollback.md`).
- After any signer restart, the operator verifies the high-water mark advanced to the last SIGNED row before resuming. If the marks disagree, stop and escalate; do not send.

## References

- Service tree: `services/desk-signer/` (README, `src/desk_signer/`, tests)
- Single-send and attestation contract: `services/desk-signer/src/desk_signer/` (`policy.py`, `attest.py`, `store.py`, `reconcile.py`)
- Live gate: `src/pumpgrok/execution/live/live_gate.py`
- Rollback and halt clearing: `docs/runbooks/live_rollback.md`
- Go-live gate order: `docs/runbooks/go_live.md`
