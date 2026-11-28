# Desk signer

Segregated single-send signing service (LIV-08, LIV-18). Holds the only send
path: every other desk component is paper-only and the live desk refuses writes.

- Loopback-only IPC: binds `127.0.0.1` (or `localhost` / `::1`) and refuses any
  other bind. Never in the default run path: the `desk-signer` compose service
  sits behind the `live` profile and never auto-starts with the paper desk.
- Socket attestation first: the signer proves its policy identity on connect
  and the desk verifies before any frame goes out. No attestation, no frames.
- Monotonic nonce window with a persisted high-water mark: reused nonces and
  nonces outside the window are refused, and a restart keeps the mark.
- Instruction-level allowlist with signer-owned blockhash and final-bytes
  verification: address lookup tables are refused unconditionally, only listed
  program/instruction pairs pass, Token-2022 destinations must be wallet ATAs,
  a desk-supplied blockhash is refused, and the final bytes must equal the
  policy-approved canonical bytes.
- Single send: the SIGNED row is fsynced before the one send call
  (`SEND_ORDER`), at most one attempt per frame (`MAX_SEND_RETRIES` is 0),
  and UNKNOWN is returned, never retried (`RETRY_ON_UNKNOWN` is False).
- Reconcile is explicit only: non-terminal rows resolve from chain state on a
  frame/command trigger or restart recovery, never on a timer.

Keys live only in the signer process environment (`DESK_SIGNER_ATTEST_KEY`,
`DESK_SIGNER_BLOCKHASH`); never in desk config, overlays, or fixtures.

Run the suite with `uv run pytest -q` (from `services/desk-signer/`).
