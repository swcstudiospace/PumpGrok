# Real-trading amendment: owner decisions, 2026-11-17

Recorded from the owner's answers in the HITL forms on 2026-11-17. This record approves no text. The exact amended text is a separate document; it applies only after the owner approves it (draft section 5, step 2; OD-01).

## Scope

- Scope decision: amend next. Nothing is built, armed or merged for live trading until the amended text is approved in one human-approved pull request.

## Part 1: safety and scope

- D-1 Approval model: arm-once. Inside an arm record that a human created, the desk sends without per-ticket approval, bound to strategy id and parameter-set hash, with a SOL notional cap up to 1.0 and an expiry up to 168 hours. Confirmed on 2026-11-17 (keep arm-once).
- D-2 Latched halt after an UNKNOWN or failed send: exit sells of positions already held proceed; the halt blocks new entries only. Set on 2026-11-17 after an earlier answer to block exit sells was changed on confirmation to match V4-12.
- D-3 KILL: ends new entries on that token path permanently in the current session; exit sells of positions already held proceed. Set on 2026-11-17 after an earlier answer to stop exit sells was changed on confirmation to match V4-12.
- D-8 V4-1 (PROJECT.md line 213): superseded by the D-1 answer.
- D-9 Paper-only constraint: lifted for v4 real trading. The constraint is the one in the approved v3 roadmap (Phase 10, precondition 8) and in the 2026-11-12 decision (v3 checkout STATE.md line 108).

## Part 2: wording and definitions

- D-4 Clause 8 heading: the draft wording ("No return claims and no derived live status as authority.").
- D-5 Closing paragraph, capital: the draft wording (live capital only through a human-armed record inside the limits in docs/RISK_POLICY.md).
- D-6 Core Value sentence (PROJECT.md line 9): the draft wording. The Evolution rule (PROJECT.md lines 241 to 246) applies to this change.
- D-7 v4 goal sentence (PROJECT.md line 19): the draft wording.
- D-10 "$20 increments": no increment rule. The $200 cap is the only hard cap.
- D-11 Zero-loss paper record in row 4: unmet. Zero losses make row 4 unmet, with a reason that the profit factor is not measurable.
- D-12 "Platform API only": the draft definition. Sends only through the signer's instruction allowlist (LIV-18). Reads only through the Phase 13 read-only allowlist.
- D-13 2026-10-28 errata draft (E1 to E5): withdrawn. The amendment draft is the sole amendment text.

## Analyst notes for the exact text (not owner decisions)

These follow from the answers above and must be settled in the exact text, where the owner approves them.

1. Exit sells after an arm record is absent or expired: the draft's arm-once wording refuses any send outside an arm record. V4-12 (kept) says exit sells proceed even with an expired arm. The exact text must carve out exit and flatten sells of positions already held.
2. Arm-once structure: the draft appends an arm-record exception to a per-ticket default, which leaves the per-ticket rule without a send path. The exact text states one send path: inside an arm record, or refused.
3. Clause 9 names approval "by ticket ID". Under arm-once it must refer to the approval clause 2 requires.

## Approval of the exact text, 2026-11-17

- Exact text (amendment-exact-text-2026-11-17.md): approved as written, including application points 1 to 6.
- Point 7, V4-1 (D-8): marked superseded by the amendment record; the arm-once model is unchanged.
- Point 8, errata (D-13): E1 to E5 withdrawn as drafted; E3 (operator-local config outside git) and E4 (USD cap rule) are dropped.
- Not applied by any agent. The owner applies and merges the text in one human-approved pull request (PRC-07; V4-4).
