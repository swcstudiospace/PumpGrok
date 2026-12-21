# Host: Muse

**Status: Tested.** Muse has no plugin manifest in this repository yet;
it loads the desk as a workspace of plain files. That is not a
theoretical path: Muse drives this desk in production paper use today
(the PumpMuse desk), which is why this page formalises the integration
instead of leaving it as folklore.

## Manifest

None. Muse reads `agents/`, `skills/` and `rules/` directly from the
repository working tree, and drives the operator CLI (`pumpgrok`, alias
`pumpdesk`) through its shell. The desk's own `AGENTS.md` and `CLAUDE.md`
are the load instructions the host follows.

## Setup

1. Clone the repository and open it as a Muse workspace.
2. Run `./scripts/check.sh` to confirm the tree is healthy.
3. Ask the host to stand the desk up from `agents/` and `skills/` in
   research mode. Working state lands under `var/`, never inside the
   instruction tree.

## Conformance

| ID | Result | Note |
|----|--------|------|
| H-01 | Met | Skills are plain `SKILL.md` files; Muse loads them natively |
| H-02 | Met | Seat definitions are plain Markdown with frontmatter |
| H-03 | Met | `rules/pumpgrok-team.mdc` is read as a standing instruction file; seat files repeat the constitution verbatim |
| H-04 | Met | Muse invokes the CLI and consumes its JSON stdout as its tool surface |
| H-05 | Met | The production paper desk runs this path; replay on the bundled fixture is the smoke path |
| H-06 | Met | Live mode refused by the desk itself, exit 3; the production desk is paper-only |
| H-07 | Met | The desk process holds no key; nothing in the Muse path asks for one |
| H-08 | Met | Tickets are created and approved by exact ID in the Muse session |

## Known gaps

- No packaged manifest: if Muse ships a plugin format, this
  integration should be re-expressed in it and this page updated.
- Status is Tested, not Supported, until a packaged manifest exists;
  the evidence for Tested is the desk's ongoing production paper run.
