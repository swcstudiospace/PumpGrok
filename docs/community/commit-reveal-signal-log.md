# Commit-reveal signal log for strategy leaders

Status: Proposed design for issue #268. Nothing here is built yet.

This page designs how a strategy leader's signal is fixed in public before its outcome is
known, and opened later, so that anyone can check a leader's track record without seeing
the strategy behind it. It implements the "private strategies, public track record" point
of [ROADMAP.md](../ROADMAP.md) section 3.1. Scope limits:

- **Design only.** No code, schema or service exists for this.
- **The profit share is out of scope.** ROADMAP section 3.1 keeps any fee or share of gains
  under legal review. Nothing here designs, assumes or enables a fee. The log is useful
  without one, as a verifiable track record for the free strategy sharing in section 3.
- **No return claims and no legal advice.** The log proves *what was signalled and when*.
  It says nothing about whether following a leader will make or lose money.

## 1. Goals and threat model

Goals: a follower can check that every scored signal was fixed before its entry window
opened, and that no committed signal was dropped, edited or reordered later; until the
reveal, a commitment tells nobody which token, side or size it holds; cherry-picking costs
the leader more than honesty and shows on the leaderboard (issue #267); and checking needs
only public data and a short script, with no trust in the maintainers or the log operator.

| Threat | Who | Defence in this design |
|---|---|---|
| Back-filling: inventing a signal after the move | Leader | Commitment must be in the log before `entry_not_before` (5.2); log time bounded by anchors (4.3) |
| Cherry-picking: revealing only winners | Leader | Every commitment is revealed by a deadline or scores as a maximum loss (6) |
| Many variants: committing to ten tokens, revealing the one that worked | Leader | Fixed slots per period; unrevealed slots score as maximum losses (6) |
| Vague exit rule chosen after the fact | Leader | Exit rule from a closed, machine-checked set; free text never scored (2) |
| Deleting losers from the log | Leader or operator | Append-only Merkle log, consistency proofs, public anchors (4) |
| Front-running by followers | Followers | Commitment hides the content; public reveal only after the entry window (5.1) |
| Leader trading ahead of followers | Leader | Not solvable by a log alone; options in section 9 |
| Operator rewriting, back-dating or refusing entries | Operator | Anchored checkpoints, consistency proofs, receipts, maximum merge delay (4) |
| Moving a thin market so a signal scores well | Leader | Liquidity floor and averaged prices in scoring (7) |
| Many identities, keeping only the lucky one | Leader | Partly open; identity age and history shown (11) |

## 2. The signal record

One record is one signal. All fields are required unless marked.

| Field | Type | Meaning |
|---|---|---|
| `v` | int | Record format version, `1` |
| `kind` | string | Always `pumpdesk.signal` |
| `leader_id` | string | The leader's pseudonymous id in the log's key registry |
| `strategy_id` | string | Opaque label the leader chooses, such as `str_breakout_a`; reveals no code (8) |
| `period` | string | UTC day the slot belongs to, `YYYY-MM-DD` |
| `slot` | int | Slot number in that period, `1..K` (6) |
| `chain` | string | `solana-mainnet` in version 1 |
| `mint` | string | Token mint address, base58 |
| `side` | string | `buy` or `sell` |
| `size_bps` | int | Size as a fraction of the leader's bankroll, in basis points, `1..S_max` |
| `entry_not_before` | string | Start of the intended entry window, UTC RFC 3339 with `Z`, whole seconds |
| `entry_not_after` | string | End of the entry window, same format |
| `exit_rule` | object | One rule from the closed set below |
| `exit_note` | string, optional | Up to 140 printable ASCII characters; shown, never scored |
| `created_at` | string | When the leader wrote the record, same format |

`exit_rule` in version 1 is one of:

- `{"type": "tp_sl_time", "take_profit_bps": int, "stop_loss_bps": int, "max_hold_s": int}`
- `{"type": "time", "max_hold_s": int}`

Every field is an integer or a short ASCII string, never a float, matching
[ADR 0002](../adr/0002-use-clock-only-time-and-integer-base-unit-money.md) (integer amounts,
`Decimal` ratios). Conditional signals ("buy if X happens") are not allowed in version 1:
a condition judged later is one more way to choose the outcome after the fact.

### 2.1 Canonical serialisation

The record is serialised with the desk's existing `canonical_json`
(`src/pumpgrok/core/idempotency.py`): sorted keys, no whitespace, JSON scalars, lists and
objects only, float leaves refused. The same function produces the bytes the desk ledger's
hash chain covers (`src/pumpgrok/ledger/store.py`), so the format is already in use.

For followers who do not run Python, version 1 also restricts every string to printable
ASCII. With that restriction and no floats, `canonical_json` output is expected to equal
RFC 8785 (JCS) output for the same record: ASCII keys sort the same way, and integers and
escapes are written the same way. This must be confirmed by a test against RFC 8785's
examples before anything is built; until then it is an expectation, not a verified fact.
A record that is not ASCII-only is refused, not escaped.

## 3. The commitment

```
record_bytes = canonical_json(record).encode("ascii")
salt         = 32 bytes from the operating system's secure random source, fresh per signal
commitment   = SHA-256( b"pumpdesk.signal.commit.v1" || 0x00 || record_bytes || salt )
```

- **Why a salt.** A signal has little entropy: a mint from a short list of active tokens,
  two sides, a few sizes and windows. Without a salt anyone could hash every likely record
  and read the signal early. A 256-bit salt makes the commitment hiding; SHA-256's
  collision resistance makes it binding (no second record opens the same commitment).
- **Why a prefix.** The tag and zero byte keep a signal commitment from equalling any other
  SHA-256 digest the desk computes.
- **Why the salt goes last.** It has a fixed length, so the input splits without ambiguity.
- A salt is never reused. A lost salt means the commitment cannot be opened, which scores as
  a maximum loss (6).

### 3.1 The signed commit envelope

The leader publishes an envelope, not the record:

```
envelope = {"v": 1, "type": "commit", "leader_id": ..., "key_id": ...,
            "period": "YYYY-MM-DD", "slot": n,
            "commitment": "<64 hex chars>", "claimed_at": "<leader clock, RFC 3339 Z>"}
sig = Ed25519.sign(leader_signal_key,
                   b"pumpdesk.signal.envelope.v1" || 0x00 || canonical_json(envelope))
```

Ed25519 is pure Ed25519 as in RFC 8032. `period` and `slot` are public on purpose, so the
slot rule (6) can be checked before any reveal.

The key is a **dedicated signal key** on the leader's own machine, never a trading wallet
key. The desk never holds private keys (constitution clause 1, cited in ROADMAP 3.1), and a
leaked signal key cannot move funds.

**Constraint from the desk's invariants.** `docs/SAFETY_INVARIANTS.md` INV-S-01 forbids
signing symbols and `ed25519` imports in the desk's `src/`, `tools/`, `scripts/`,
`services/` and `ci/` trees, except the owner-approved, decode-only
`src/pumpgrok/core/ed25519_point.py`. So:

- Leaders sign with their own tooling, outside the desk codebase.
- *Verifying* Ed25519 signatures inside the desk would need its own owner-approved,
  verify-only amendment and an independent review of that code, as
  [decisions/ed25519-point-primitive.md](../decisions/ed25519-point-primitive.md) shows for
  the decoder (the `cryptography` package was not approved). This is open question 1.
- The desk's HMAC records (`src/pumpgrok/ledger/operator_choices.py`,
  `src/pumpgrok/tools/desk/_tokens.py`) are no substitute: HMAC uses a shared secret, so a
  follower able to check it could also forge it.

## 4. The append-only log

### 4.1 Entries

The log accepts four entry types: `commit` (envelope and signature), `reveal` (5), `key`
(enrol, rotate, revoke; 10) and `checkpoint` (4.2). Each accepted entry gets a contiguous
`seq`, a `log_time` from the operator's injected Clock (ADR 0002), and `prev_hash` and
`hash` in the desk ledger's pattern (`src/pumpgrok/ledger/store.py`): the hash covers
`prev_hash, seq, log_time` and the canonical entry, genesis `prev_hash` is 64 zeros, and
updates and deletes are refused at the storage layer.

The log refuses a `commit` whose signature fails, whose key is not active at `log_time`,
whose `(leader_id, period, slot)` already exists, whose slot is outside `1..K`, or whose
`period` is not the current or next UTC day.

### 4.2 Merkle tree and checkpoints

A hash chain alone makes a follower download the whole log to check one entry. So entries
are also leaves of a Merkle tree built as in Certificate Transparency 2.0 (RFC 9162 section
2.1): leaf hash `SHA-256(0x00 || entry)`, node hash `SHA-256(0x01 || left || right)`. That
gives **inclusion proofs** (one commitment is in a tree of a given size) and **consistency
proofs** (a newer tree extends an older one, so nothing earlier changed or vanished).

Every `T` minutes (proposed 10) the log writes a `checkpoint` with `tree_size`, `root_hash`
and `log_time`, and promises a **maximum merge delay** (RFC 9162's term): every entry it
acknowledges appears in a checkpoint within that delay, proposed one interval.

On acceptance the log returns a receipt: `seq`, entry `hash` and `log_time`. RFC 9162 logs
and Sigstore Rekor sign such receipts with the log's key; whether this log may hold a key
depends on where it runs (open question 2). Even unsigned, a receipt plus the leader's signed
envelope is public evidence if the entry is missing from the next anchored checkpoint.

### 4.3 Anchoring checkpoints to a public timestamp

The operator's `log_time` is only as honest as the operator. A root anchored outside the
operator's control at time A proves every entry in that tree existed before A. The desk
already names this gap: `operator_choices.py` says rolling back both its records and the
ledger "is not detectable without an external anchor".

| Option | How | Cost | Delay to proof | Key needed | Trust |
|---|---|---|---|---|---|
| Solana Memo program | One transaction per checkpoint, root hash in a memo | Base fee 5,000 lamports per signature plus any priority fee (Solana docs); fiat cost not checked | Seconds | Yes, a funded fee payer | Solana ledger |
| OpenTimestamps | Root sent to public calendars, aggregated into Bitcoin transactions | No fee to the submitter found for public calendars; not checked | Hours, until a Bitcoin block | No | Bitcoin; calendar availability |
| RFC 3161 timestamp authority | Root sent to a TSA, signed token kept | Varies by provider; not checked | Seconds | No (client side) | The TSA's key and practices |
| Sigstore Rekor (public instance) | Signed record of the root logged | Public-good service; usage limits not checked | Seconds | Yes, to sign the entry | Rekor operators and its own log |

Recommendation: **OpenTimestamps for every checkpoint** (no key, so no INV-S-01 question,
widely checkable) **plus an RFC 3161 token** for a fast proof while Bitcoin confirms. A
Solana Memo anchor sits on the chain the desk trades on, but needs a funded signing key; it
would have to live in a separate service outside the desk codebase and never be a trading
wallet (open question 3).

**Witnesses.** Anyone (followers' desks, the Discord bot from ROADMAP section 3, volunteers)
may check each checkpoint's consistency proof and anchor. Two checkpoints of the same size
with different roots prove operator misbehaviour.

## 5. Reveal

### 5.1 When a reveal is allowed

A `reveal` entry holds `commit_seq`, the full `record` and the `salt` in hex. The log accepts
it only after `entry_not_after` has passed, so a public reveal never announces a signal while
its entry window is open. The deadline is public from the moment of commit:

```
reveal_deadline = log_time(commit) + R        # R proposed 72 hours
```

Anyone can check a reveal, so it needs no signature to be sound; the leader may sign it
anyway. A leader may also hand the record and salt privately to opted-in followers before
the window; each can check it against the public commitment, which stops the leader telling
different followers different things within one slot. How followers receive signals belongs
to the following design, not to this log.

### 5.2 Validity rules for a revealed record

A reveal is **valid** only if all of these hold:

1. The hash of record and salt equals the commitment.
2. `leader_id`, `period` and `slot` in the record equal the envelope's.
3. `log_time(commit) - 10 min <= created_at <= log_time(commit)`.
4. `entry_not_before >= log_time(commit)`: the window opens after the commitment is logged.
5. `entry_not_after - entry_not_before <= W_max` (proposed 60 minutes).
6. `1 <= size_bps <= S_max`; the exit rule is a known type with values in range, and its
   `max_hold_s` ends before `reveal_deadline`.
7. The record is ASCII-only and round-trips through `canonical_json` unchanged.

An invalid reveal is treated exactly like no reveal (6).

### 5.3 Follower verification (pseudocode)

```
def verify_leader(log, leader_id, anchors):
    cps = log.checkpoints()                                  # 1. the log itself
    for prev, cur in pairs(cps):
        assert verify_consistency(prev, cur, log.consistency_proof(prev, cur))
        assert anchors.time_of(cur.root_hash) <= cur.log_time + ANCHOR_SLACK
    latest = cps[-1]
    keys = replay_key_entries(log.entries(type="key", leader=leader_id))   # 2. keys (10)
    results = []
    for c in log.entries(type="commit", leader=leader_id):  # 3. every commitment
        assert verify_inclusion(c.hash, c.seq, latest, log.inclusion_proof(c, latest))
        k = keys.active_at(c.log_time, c.envelope.key_id)
        assert k is not None
        assert ed25519_verify(k.public, ENVELOPE_TAG + canonical_json(c.envelope), c.sig)
        r = log.first_reveal_for(c.seq)
        if r is None or r.log_time > c.log_time + R:
            results.append(Outcome(c, "unrevealed")); continue
        digest = sha256(COMMIT_TAG + canonical_json(r.record).encode("ascii") + r.salt)
        if digest != c.envelope.commitment or not rules_5_2_hold(c, r):
            results.append(Outcome(c, "invalid")); continue
        results.append(Outcome(c, "valid", record=r.record))

    assert no_duplicate_slots(results) and all(1 <= o.slot <= K for o in results)  # 4.
    return score(results)                                   # section 7
```

## 6. Rules that make cherry-picking visible

1. **Fixed slots.** Each leader has `K` slots per UTC day (proposed 5), each usable once.
   Unused slots cost nothing. This caps how many variants a leader can spread across, much as
   the desk's trial ledger caps backtest variants (`src/pumpgrok/backtest/trials.py`).
2. **Reveal or lose.** A commitment unrevealed at its deadline, or revealed invalidly, scores
   as a loss of `S_max` basis points of bankroll: the largest loss any valid signal can record,
   since a long position can lose at most its whole size. Hiding a loser is never better than
   revealing it.
3. **Counted in the open.** Commits, valid reveals, unrevealed and invalid counts appear next
   to every score.
4. **Scoring fixed in advance.** The scoring version in force at a commit's `log_time` applies,
   so a later rule change cannot rescue or sink an old signal.
5. **No deletion.** Append-only storage, consistency proofs and anchors mean a removed entry
   breaks every later proof.

`S_max` is a programme constant. A natural default is the desk's per-trade limit of 2 % of
equity (200 basis points; [RISK_POLICY.md](../RISK_POLICY.md) section 2.2), but that is the
maintainers' decision.

## 7. Scoring against market data and the leaderboard

Each valid reveal becomes one number, its contribution to bankroll in basis points, using
recorded market data and the desk's paper discipline:

- **Data.** Recorded trades and pool state for the mint, each sourced and UTC-timestamped
  ([ASSURANCE.md](../ASSURANCE.md) section 1). Missing data gives `void_no_data`: shown, not
  scored, never a win.
- **Liquidity floor.** Pool liquidity below a floor just before `entry_not_before` gives
  `void_illiquid`. It is judged before the window, so pumping a thin token after signalling it
  earns nothing.
- **Entry.** The desk's paper fill model, the one replay uses, from `entry_not_before`. No fill
  inside the window gives `void_no_fill`.
- **Exit.** The exit rule simulated over recorded data, with prices averaged over a short
  interval rather than one print, because thin memecoin prints can be faked by wash trading
  (ASSURANCE.md section 6).
- **Costs.** Fees and slippage from the same cost model as paper runs.
- **Contribution.** `size_bps * trade_return`, in integers and `Decimal`, never floats
  (ADR 0002). `sell` signals are recorded but not scored in version 1 (open question 6).
- **Reproducible.** The scorer's version id is a digest of its code and parameters, like
  strategy version ids (`src/pumpgrok/strategies/base.py`), so anyone with the same recorded
  data gets the same numbers.

Feed to the leaderboard (issue #267), per leader and period: counts of commits, valid,
unrevealed, invalid and each void kind, plus each scored contribution; over the leader's
history, the cumulative series, its maximum drawdown, the worst single signal, the data
window and the signal count. Ranking follows ROADMAP section 3: graded evidence with losses
and drawdown beside any gain, never a headline return. Eligibility needs enough history,
proposed to mirror the desk's own bar of at least 30 days (`src/pumpgrok/backtest/grading.py`).

## 8. Privacy: what a reveal leaks

- **Before reveal:** only that the leader used a slot on a given day, and when. Activity
  patterns (time of day, frequency) are visible.
- **After reveal:** the full signal. Over many reveals an observer can infer much of the
  strategy: which kinds of token, how soon after launch, typical sizes and holding times.
  Commit-reveal hides a strategy's code, not its behaviour. Leaders should know this first.
- **`strategy_id`** is a label, not a digest of code. A later record version could add a
  salted commitment to the leader's strategy version id; version 1 has no such field.
- **Identity.** `leader_id` is pseudonymous. Linking it to a person, wallet or Discord account
  is the leader's choice; disclosing fills (9) would link a wallet.

## 9. Front-running and conflicts of interest

- **Followers ahead of the leader:** prevented in the public log by hiding (3) and by opening
  reveals only after the window (5.1).
- **Leader ahead of followers** (ROADMAP 3.1, "Conflicts of interest"): a log cannot see the
  leader's own trades. Open options: an optional `leader_fills` field in the reveal listing the
  leader's Solana transaction signatures, checkable on-chain (this links a wallet); a minimum
  delay between a private opening and the window; a public flag when disclosed fills come
  before the window.
- **Many followers on one signal** is coordinated buying in effect; that limit belongs to the
  following design (per-follower limits, spread-out execution; ROADMAP section 3).

## 10. Failure cases and key rotation

A leader enrols with a `key` entry holding a signal public key and a second, offline
**recovery** public key. Key entries are log entries, so their history is checkable.

| Event | Entry | Effect |
|---|---|---|
| Planned rotation | `key/rotate`, signed by old and new key | New key active from its `log_time`; old commitments stay valid |
| Suspected compromise | `key/revoke`, signed by the recovery key | Later commits by that key refused; earlier ones stand and must still be revealed |
| Lost signal key | `key/rotate`, signed by the recovery key | As rotation; open commitments can still be revealed, since reveals need the salt, not the key |
| Lost recovery key | None in-protocol | Leader re-enrols as a new identity with no history |

A thief with a signal key can commit junk the leader cannot reveal, which scores as maximum
losses until revocation. That is deliberate: "my key was stolen" cannot excuse hidden losers,
and fast revocation is in the leader's interest.

| Other failure | Handling |
|---|---|
| Lost salt or record | Cannot be opened; scores as unrevealed. Leaders back up each salt with its record |
| Leader clock wrong | `claimed_at` is informational; rules use `log_time`. `created_at` outside the 10-minute bound makes the reveal invalid |
| Log down | No commits, so nothing scores then. Reveal deadlines inside a published outage are extended by its length, recorded as a log entry |
| Anchor service down | Checkpoints continue; anchors are added when it returns, and the gap is visible |
| Operator misbehaviour | Witnesses publish the conflicting checkpoints or missing receipt; a new log is seeded from the last consistent checkpoint (open question 4) |
| Hash or signature break | Records and envelopes carry a version and domain tag, so version 2 can change algorithms while version 1 entries stay checkable as of their anchors |

## 11. Open questions

1. May the desk verify Ed25519 signatures through an owner-approved, verify-only INV-S-01
   amendment with its own review, or should verification live in a tool outside the desk tree?
2. Does the log run in this repository (and so under INV-S-01) or as a separate service? Does
   it hold a key to sign receipts and checkpoints, or rely on anchors alone?
3. Is a Solana Memo anchor wanted, given it needs a funded key in a separate service?
4. Who operates the log, who are the first witnesses, and what happens if the operator is
   caught misbehaving?
5. Values for `K`, `S_max`, `R`, `W_max`, `T`, the liquidity floor and the eligibility bar.
6. How `sell` signals are scored: as an exit of a holding, as a short where one exists, or not.
7. Sybil resistance: one person running many identities and promoting the lucky one. Options
   include identity age, minimum history, vetting at enrolment, or showing how many identities
   joined together. None is complete.
8. Whether `leader_fills` disclosure is required, optional or left out.
9. Whether `period` should be a UTC day or longer for slower strategies.
10. The log is permanent by design, so a leader cannot erase their record. Whether programme
    terms must say so is for the legal review, not answered here.

## References

- RFC 8032, Edwards-Curve Digital Signature Algorithm (EdDSA): https://www.rfc-editor.org/rfc/rfc8032
- RFC 8785, JSON Canonicalization Scheme (JCS): https://www.rfc-editor.org/rfc/rfc8785
- RFC 9162, Certificate Transparency Version 2.0: https://www.rfc-editor.org/rfc/rfc9162
- RFC 3161, Time-Stamp Protocol (TSP): https://www.rfc-editor.org/rfc/rfc3161
- OpenTimestamps: https://opentimestamps.org/
- Sigstore Rekor overview: https://docs.sigstore.dev/logging/overview/
- Solana fee structure: https://solana.com/docs/core/fees/fee-structure
- Solana cookbook, adding a memo: https://solana.com/developers/cookbook/transactions/add-memo
- SPL Memo program source: https://docs.rs/crate/spl-memo/latest/source/src/lib.rs
