# Host: Cursor

**Status: Supported.**

## Manifest

`.cursor-plugin/plugin.json`: name `pumpgrok`, PumpDesk display identity,
AGPL-3.0. The manifest points at `./skills/`, `./agents/` and `./rules/`
directly.

## Setup

Clone the repository and open it in Cursor. The plugin manifest exposes
the desk's skills, agents and rules; run `./scripts/check.sh` once after
cloning to confirm the tree is healthy. The operator CLI is available
from Cursor's integrated terminal.

## Conformance

| ID | Result | Note |
|----|--------|------|
| H-01 | Met | Skills load via the manifest's `skills` path |
| H-02 | Met | Seat definitions load via the manifest's `agents` path |
| H-03 | Met | The desk rule loads via the manifest's `rules` path |
| H-04 | Met | CLI invoked from the integrated terminal; JSON stdout |
| H-05 | Met | Paper replay runs via the CLI on the bundled fixture |
| H-06 | Met | Live mode refused by the desk itself, exit 3 |
| H-07 | Met | No step handles key material |
| H-08 | Met | Ticket commands run in the terminal; approval by ticket ID in chat |

## Known gaps

None specific to this host.
