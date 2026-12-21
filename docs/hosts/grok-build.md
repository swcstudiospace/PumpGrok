# Host: Grok Build

**Status: Supported.**

## Manifest

`.grok-plugin/plugin.json` (plugin) and `.grok-plugin/marketplace.json`
(marketplace): name `pumpgrok`, PumpDesk display identity, AGPL-3.0. The
plugin manifest points at `./skills/`, `./agents/` and `./rules/`.

## Setup

Open the repository in Grok Build; the manifests load the skills to run
the desk. Run `./scripts/check.sh` once after cloning to confirm the
tree is healthy.

## Conformance

| ID | Result | Note |
|----|--------|------|
| H-01 | Met | Skills load from the plugin manifest |
| H-02 | Met | Seat definitions load as agents |
| H-03 | Met | Desk rule loads with the plugin tree |
| H-04 | Met | CLI available in the host environment; JSON stdout |
| H-05 | Met | Paper replay runs via the CLI on the bundled fixture |
| H-06 | Met | Live mode refused by the desk itself, exit 3 |
| H-07 | Met | No step handles key material |
| H-08 | Met | Ticket flow is the desk's native loop |

## Known gaps

None specific to this host. The marketplace manifest's source URL is the
real repository URL (the `your-org` placeholder is gone); the old
`swcstudiospace/PumpGrok` address redirects to
<https://github.com/swcstudiospace/PumpDesk>.
