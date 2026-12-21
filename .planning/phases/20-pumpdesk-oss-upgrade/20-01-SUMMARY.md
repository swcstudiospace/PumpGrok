# Phase 20, Wave 1 — Summary (landed 2026-12-21)

Rename and identity landed as three single-seat PRs, each merged on fully
green CI:

| PR | Seat | Merge commit | Content |
|----|------|--------------|---------|
| #224 | bot-00-chief | e10038b5 | README, SETUP.md, plugin.json and host manifest display naming to PumpDesk; this phase plan |
| #225 | bot-02-risk | e6711878 | pyproject description, `pumpdesk` CLI alias, `docs/RENAME.md` |
| #226 | bot-09-journal | 6b8cea69 | CHANGELOG entry for the rename |

Also live outside the repo (owner-side, verified on read-back): the GitHub
repository description and 18 host-neutral topics were set to the PumpDesk
identity before the wave opened.

Deliberate non-changes, per the rename decision in 20-01-PLAN.md: the
Python package name `pumpgrok`, the `PUMPGROK_*` environment variables and
the plugin machine names are unchanged; the GitHub repository rename
itself remains the owner's final switch.

## Held residual

The `your-org` placeholder URLs (`.claude-plugin/marketplace.json`,
`.grok-plugin/marketplace.json`, `SETUP.md`) are still in place. Replacing
them requires shrinking `PLACEHOLDER_ALLOWLIST` in `scripts/check.sh` in
the same change (the linter requires the hit set to equal the allowlist
exactly), and the two halves belong to different seats (bot-00-chief and
bot-02-risk). No single-seat PR can land it without turning the linter
red, and a combined PR would violate G-1. Held for an owner decision —
for example, an owner-approved cross-seat exception PR. Recorded in
`docs/RENAME.md` as a follow-up.
