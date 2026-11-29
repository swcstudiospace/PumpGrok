# Constitution amendment, 2026-11-29 (APPROVED — application queued)

Status: APPROVED by the owner (Ove) on 2026-11-29, as drafted, via explicit
confirmation in Muse ("Approve the INV-S-01 amendment as drafted").
Drafted by Muse (Muse) on 2026-11-29 at the owner's direction to
implement the live-adapter upgrade scoped in
`~/trading-desk/research/live-adapter-scope.md` (WP0/WP1), following the
precedent of AMENDMENT-2026-10-25.md. Application (the three edits in the
Scope section, plus the tx_builder solders refactor) is queued as Slice 3
on branch `bot-02-risk/live-adapter`, after Slice 2 lands, with receipts.
Approval authorises only those edits — not enabling live, not registering
the adapter, not opening any gate row.

## Why

Slice 1 of the live-adapter build (branch `muse/live-adapter`) proved
empirically that `import solders` fails safety tests anywhere under
`src/pumpgrok`, with no quarantined-package exemption:

- `tests/safety/test_signer_isolation.py::test_desk_tree_holds_no_key_material_or_venue_import`
  line-scans every file under `src/pumpgrok` for `import solders` /
  `from solders`.
- `tests/safety/test_import_graph_no_live.py::test_live_package_holds_no_network_client`
  (D-04) lists `solders` as a banned network root in `execution/live/`.

The transaction builder therefore currently parses the Solana versioned-
transaction wire format with a stdlib-only parser (cross-checked against
solders on the test side). That is a deliberate workaround, not a design
choice: a hand-rolled wire parser is exactly the kind of code a mature
codebase should not maintain when a canonical library exists.

## Scope of the proposed change (narrow)

1. `docs/SAFETY_INVARIANTS.md`, INV-S-01 row: add one owner-approved
   exemption, in the style of the existing `ed25519` decode-only exemption:

       Owner-approved amendment (2026-11-29): an import of `solders` is
       allowed only in `src/pumpgrok/execution/live/tx_builder.py`, and
       only for transaction decoding and unsigned-transaction construction
       (VersionedTransaction / MessageV0 decompilation and inspection).
       That module must not name or use `Keypair`, `Signer`, `sign`,
       `sign_message`, `sign_transaction`, or any key-generation or
       key-loading symbol; every signing-symbol rule in this invariant
       continues to apply to it in full, and the import remains forbidden
       in every other module under src/, tools/, scripts/, hermes/,
       services/ and ci/.

2. `tests/safety/test_signer_isolation.py`: exempt exactly the one path
   `src/pumpgrok/execution/live/tx_builder.py` from the `import solders`
   line-scan; add an assertion that this module contains none of the
   signing symbols listed above.

3. `tests/safety/test_import_graph_no_live.py`: remove `solders` from the
   banned network roots for `execution/live/` only insofar as the import
   occurs in `tx_builder.py`; the D-04 ban on actual network clients
   (httpx/websockets venue calls) in the live package is unchanged.

## Explicitly unchanged

- Constitution clauses 1–9 (`rules/pumpgrok-team.mdc`): untouched. Live
  sends still require a human arm record (clause 2); the desk process still
  holds no key and no signing symbol (clause 1).
- INV-S-02 / INV-S-03 (no live-write tools in rosters): untouched.
- The live gate, all overlays (`[live] enabled = false`), and the adapter
  registry: untouched. This amendment, if approved and applied, makes the
  gate no easier to open; it only changes how the transaction builder may
  parse transactions.
- The desk-signer service and its key custody model: untouched.

## Effect if approved and applied

- `tx_builder.py` replaces its stdlib wire parser with solders decoding;
  the parser is deleted, and the existing cross-check test becomes a
  direct behaviour test.
- All other Slice-1 blockers remain blockers (Fill.venue_tx_ref core type,
  ledger live source / SIGNED event, signer policy for swap frames) and
  each will need its own scoped change or amendment.

## Owner decision required

Approve as drafted / approve with changes / reject. Approval authorises
applying the three edits above on branch `muse/live-adapter` and
re-running `pytest -q tests/safety tests/live` plus `scripts/check.sh`
with receipts. It does not authorise enabling live, registering the
adapter, or opening any gate row.
