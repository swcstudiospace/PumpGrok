# Phase 20 — Summary: PumpDesk OSS upgrade (closed 2026-12-21)

Five waves, nine pull requests, every one merged on fully green CI by
the repository's normal automation. The display identity is PumpDesk
throughout; the machine identity (`pumpgrok` package, `PUMPGROK_*`
environment, plugin names) is unchanged by design.

| Wave | PRs | Merges | Outcome |
|------|-----|--------|---------|
| 1 Rename & identity | #224 CHIEF, #225 RISK, #226 JOURNAL | e10038b5, e6711878, 6b8cea69 | README/SETUP/manifests renamed, `pumpdesk` CLI alias, docs/RENAME.md, CHANGELOG |
| 2 Docs & community | #227 CHIEF, #228 RISK | c5ce2c22, b353abdb | README rewritten and deduped (constitution first, host matrix, badges); CONTRIBUTING, code of conduct, issue forms, PR template |
| 3 Host expansion kit | #229 CHIEF, #230 RISK | 8e09eadd, ab405894 | docs/hosts kit + H-01..H-08 checklist, DotAgents generator + generated `.agents/` tree (45 files), Muse formalised as Tested, Cue draft with ambiguity recorded |
| 4 Strategy pack + marketing | #231 RISK, #232 CHIEF | 44f047e3, 3b8117ae | docs/strategies (format, registry, two worked paper-replay examples, Telegram SCOUT design spec) and docs/marketing (launch drafts, demo script, diaries outline) under no-return-claims discipline |
| 5 Application pack | (programme files, no repo PR) | — | Claude for Open Source pack prepared for the owner: eligibility checklist (Ecosystem Impact Track; the unmet 20-contributor bar stated plainly), a 309-word application statement, submission steps |

## Notable engineering events

- The repo's G-1 single-seat law decomposed each wave into one PR per
  owning seat; the brief's one-PR-per-wave shape yielded to it.
- Receipt files must match the `.gitignore` admission glob
  `.receipts/bot-0*/v4-p*.json` (gate-self-test); all phase receipts
  follow it.
- Wave 3's generated `.agents/` copies carry the constitution amendment
  finals, so the closed-world guard
  (`tests/safety/test_amendment_copies_complete.py`) now enumerates
  them beside their sources, following the `prompts-assembled/`
  precedent.
- The review automation's round-1 fix commit on PR #229 added its
  shadow artifact (`.muse-review-artifacts/shadow-1.json`, owned by
  bot-02-risk) to a CHIEF branch and tripped G-1; removed in-seat. If
  the automation keeps writing that artifact into PR branches, the
  path needs an ownership ruling to stay stable.
- One CI failure (`test_serve_marks_held_position_and_trades_beside_it`
  on PR #230 round 1) did not reproduce locally or on re-run and is
  recorded on the PR as a flake.

## Held items (owner decisions, unchanged by this phase)

1. **Placeholder URLs**: replacing `your-org` in the marketplace
   manifests and SETUP.md is atomically coupled to
   `PLACEHOLDER_ALLOWLIST` in `scripts/check.sh` across two seats and
   cannot land as single-seat PRs under G-1. Needs an owner-approved
   cross-seat exception or an ownership change.
2. **GitHub repository rename** to PumpDesk: the owner's final switch;
   redirects preserve stars, forks and links.
3. **Application submission**: the owner submits personally under his
   own GitHub sign-in; the pack is ready in the programme's goal files.
