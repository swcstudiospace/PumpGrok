# Host: Claude Code

**Status: Supported.**

## Manifest

`.claude-plugin/plugin.json` (plugin) and `.claude-plugin/marketplace.json`
(marketplace): name `pumpgrok`, PumpDesk display identity, AGPL-3.0.

## Setup

Add the marketplace from `.claude-plugin/marketplace.json`, install the
`pumpgrok` plugin, then open the repository in Claude Code. The plugin
exposes the desk's `skills/`, `agents/` and `rules/`; run
`./scripts/check.sh` once after cloning to confirm the tree is healthy.

## Conformance

| ID | Result | Note |
|----|--------|------|
| H-01 | Met | Skills load from the plugin manifest |
| H-02 | Met | Seat definitions load as agents |
| H-03 | Met | The desk rule loads with the plugin; on runtimes without persistent bots the rule file itself directs subagent or role-labelled passes |
| H-04 | Met | The CLI is invoked from the host shell; JSON stdout parses directly |
| H-05 | Met | Paper replay runs via the CLI on the bundled fixture |
| H-06 | Met | Live mode refused by the desk itself, exit 3 |
| H-07 | Met | No install or load step handles key material |
| H-08 | Met | Ticket commands run in the host session; approval by ticket ID happens in chat |

## Known gaps

The marketplace manifest's source URL still carries the placeholder
organisation (`your-org`). Replacing it is atomically coupled to the
linter allowlist in `scripts/check.sh` across two owning seats and is
held for an owner decision (see
`.planning/phases/20-pumpdesk-oss-upgrade/20-01-PLAN.md`). Until it lands,
install from a local clone of this repository rather than the marketplace
URL.
