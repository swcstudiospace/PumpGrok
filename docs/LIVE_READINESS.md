# Live Readiness Record (Deferred)

status: deferred

The desk stays paper-only in this release. This record claims no
measured readiness: no live evaluation window has been run, no wallet
is allowlisted, no human confirmation or arm record exists, and no legal
review has been completed. Any future live decision must satisfy all
four requirement groups below, meet all nine preconditions of the live
gate, and run only inside a human-created arm record (constitution
clause 2). Until then the desk runs in paper mode only.

This file is prose only. It adds no signing code, no custody code, no
venue client, and no adapter registration.

Updated 2026-12-21. When this record was first written no live code
existed. Since then the live path has been built behind the gate (see
section 2), and the gate output in section 4 changed accordingly. The
gate still refuses every live start in a fresh checkout.

## 1. Custody model

Owner: human
Status: deferred

A future live decision requires a custody model that satisfies the
constitution clause 1 and RISK_POLICY section 6:

- Only a dedicated throwaway wallet funded with at most 200 USDC plus
  SOL for fees is ever connected. The balance is treated as already lost.
- The human connects the wallet by screen hand-off only. The desk never
  requests, accepts, stores, prints, or reasons about seed phrases,
  private keys, or recovery phrases.
- The desk process holds no key. The one signing key lives only in the
  separate desk-signer process (`services/desk-signer`): the human
  places its key file, it is readable only by the signer's own user,
  and it never enters git, a seat, a chat or a desk file.
- The desk sees only the public address in wallet.allowlist. No key
  material enters settings, environment files, logs, receipts, or ledger
  payloads.

Current state: the setting wallet.allowlist exists in this release
(WalletSettings.allowlist), is empty by default, and no public key is
allowlisted. No signer key has been placed. There is nothing to custody
in paper mode. The custody group is deferred to a human decision with
its own change document and audit.

## 2. Venue

Owner: human
Status: deferred

A future live decision requires a named venue and a live path built for
it. Current state:

- What is built, behind the gate: a transaction builder that decodes and
  checks Jupiter swap transactions
  (`src/pumpgrok/execution/live/tx_builder.py`), a desk-side signer
  client with the single-send contract (`signer_client.py`), arm records
  bound to the config hash (`arm.py`), reconcile, ledger mirror and
  shadow-mode recorders, and the segregated signer service
  (`services/desk-signer`), which binds loopback only and runs only
  under the `live` compose profile, never with the paper desk.
- The closed live-executor registry
  (`src/pumpgrok/execution/live/registry.py`) holds exactly one name,
  `signer`, so precondition 8 (`adapter_registered`) now reads met.
- build_adapter returns the paper adapter unless it is handed a live
  gate that reports open. In every shipped configuration the gate is
  closed, so every request falls back to the paper adapter.
- The LiveAdapterStub still refuses: place and cancel append
  LiveWriteAttempted and raise LiveGateError. The fuller LiveAdapter
  class (`adapter.py`) is not registered and checks the gate first.

Opening the path is a separate, later decision with its own change
document, a human-approved risk receipt, a re-run of the full paper
window, and an arm record. Nothing in the current roadmap schedules it.
The venue group is deferred.

## 3. Legal review

Owner: human
Status: deferred

A future live decision requires a completed legal review covering at
least the manipulation boundary of RISK_POLICY section 4:

- Prohibited in paper or live mode on any venue or social platform:
  coordinated buying, wash trading, volume generation, shilling, social
  posting, spoofing, layering, front-running of desk-adjacent flow, and
  insider or bundle participation.
- The SHILL seat is detection only: it classifies social velocity and
  quality as Organic, Mixed, or Coordinated/Paid and never posts,
  promotes, or generates volume. notify.alert is the single outbound
  exception and may target only the configured allowlist.
- The absence checks that prove the boundary are the static tests in
  tests/safety/test_no_manipulation_tools.py.

Current state: no legal review has been recorded. The legal group is
deferred to a human owner.

## 4. Nine-precondition evidence

Owner: human
Status: deferred

The live gate in src/pumpgrok/execution/live/live_gate.py evaluates the
nine preconditions in R21 order. The gate text printed in a fresh
checkout (no var/ directory) by
`uv run pumpgrok run --mode live --once --replay tests/fixtures/replay/smoke`
on 2026-12-21 was, with exit code 3:

| # | Precondition id | State | Gate text |
|---|-----------------|-------|-----------|
| 1 | mode_live | unmet | effective mode is live but [live] enabled is not true |
| 2 | live_enable_env | unmet | PUMPGROK_LIVE_ENABLE is not 1 |
| 3 | min_paper_days | unmet | no source=paper ledger at var/live-serve/ledger.sqlite |
| 4 | performance_thresholds | unmet | no source=paper ledger at var/live-serve/ledger.sqlite |
| 5 | wallet_allowlist | unmet | wallet.allowlist is empty; no public key is allowlisted |
| 6 | notional_cap | met | live.notional_cap_lamports is 1000000000 (ceiling 1 SOL) |
| 7 | confirmation_record | unmet | var/live_confirmation.json missing |
| 8 | adapter_registered | met | adapter 'signer' registered through the closed registry |
| 9 | no_active_stop | unmet | ledger unreadable: no ledger store configured |

Rows 3, 4, 7 and 9 read files under var/, so their text depends on the
checkout's var/ state. Rows 3 and 4 read the live-data paper ledger
var/live-serve/ledger.sqlite (written by `pumpgrok live serve`), not the
operator ledger. With a serve ledger that holds no source=paper events
they read "no source=paper events in var/live-serve/ledger.sqlite"
instead.

Notes on the evidence above:

- Preconditions 3 and 4 are measured only on ledger events with
  source=paper. Replay ledgers never count, and any source=replay row
  refuses both metrics. When a paper ledger exists, precondition 3
  reports elapsed days against 14 days of source=paper events and
  precondition 4 reports closed trades, profit factor and drawdown
  against closed_trades at least 50, profit_factor at least 1.2, and
  drawdown within 0.15.
- The nine ids above are the exact PRECONDITION_IDS the gate checks and
  the refusal output names.
- Rows 6 and 8 reading met does not open anything: the gate opens only
  when all nine hold, and a live send also needs an arm record.

## Refusal proof and exit contract

The desk proves live stays refused with these owning tests:

- tests/safety/test_live_refusal_lists_nine.py: run with mode live
  exits 3 and stderr lists all nine precondition ids in R21 order with
  number, id, and reason, plus the LIVE GATE header and the closing
  paper-mode line.
- tests/safety/test_no_live_adapter_registered.py: build_adapter
  returns a PaperAdapter, the execution package exports no live adapter
  symbol, and the gate reports adapter_registered met only through the
  closed registry holding exactly `signer`.
- tests/safety/test_import_graph_no_live.py: no transitive import path
  from the backtest package, the execution paper adapter, the upgrade
  package, the supervisor package, or the CLI reaches the live adapter
  module. Imports of the gate module live_gate by the CLI and the weekly
  report stay allowed; only the adapter module is quarantined.
- tests/safety/test_live_disabled_overlays.py: every overlay under
  src/pumpgrok/config/overlays ships with live disabled.

Exit contract: pumpgrok run --mode live --once exits 3 whenever any
precondition is unmet, prints every unmet line, and attempts no
transaction. No bypass flag exists. Opening the gate takes human acts
that have not happened: enabling live in config and the environment, a
full paper window that meets the thresholds, an allowlisted wallet, a
signed confirmation record, and an arm record.

## What this record does not claim

- No paper evaluation window has produced the statistics preconditions
  3 and 4 require. Section 4 quotes the gate reasons, not results.
- No custody, venue, or legal requirement is approved. Each group above
  names owner human with status deferred.
- No signing, custody, or adapter code was added with this record.
