# Host: Grok Bot

**Status: Supported.** Grok Bot is the desk's original host; the desk was
built for it first and the full bootstrap is written for it.

## Manifest

`plugin.json` at the repository root (agent-plugins schema): name
`pumpgrok`, PumpDesk display identity, AGPL-3.0.

## Setup

Follow [SETUP.md](../../SETUP.md) top to bottom: clone, local folders,
skill library, ten seats, Trading Floor group chat, written desk record.
Setup writes only local folders and files; no keys, no real trades.
Estimated 15-25 minutes.

## Conformance

| ID | Result | Note |
|----|--------|------|
| H-01 | Met | Skills load from `skills/` via the manifest |
| H-02 | Met | Ten seats stood up by the SETUP.md bootstrap |
| H-03 | Met | `rules/pumpgrok-team.mdc` is the desk's always-on rule |
| H-04 | Met | Seats call the operator CLI; JSON stdout is the tool surface |
| H-05 | Met | Replay cycle is the Phase 1 executable path (`docker compose run --rm pumpgrok run --mode paper --once --replay tests/fixtures/replay/smoke` runs one replay cycle and exits 0) |
| H-06 | Met | Live mode refused by the desk itself, exit 3 |
| H-07 | Met | Bootstrap never handles key material |
| H-08 | Met | Ticket flow and human approval by ticket ID are the desk's native loop |

## Known gaps

None specific to this host. The clone URLs in the manifests and
`SETUP.md` are the real repository URL; the old
`swcstudiospace/PumpGrok` address redirects to
<https://github.com/swcstudiospace/PumpDesk>.
