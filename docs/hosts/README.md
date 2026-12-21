# Host expansion kit

PumpDesk is one desk that runs on many AI agent hosts. The desk itself is
host-neutral: ten seat definitions (`agents/`), 35 skills (`skills/`), one
always-on constitution (`rules/pumpgrok-team.mdc`) and a read-only operator
CLI (`pumpgrok`, alias `pumpdesk`). A host integration is the thin layer
that loads that tree into a particular runtime.

This kit is the contract every host integration follows, plus one page per
host with its manifest, setup path and conformance result.

## What a host integration must provide

1. **A manifest** in the host's native plugin format, pointing at the
   canonical tree (`agents/`, `skills/`, `rules/`). The manifest names the
   plugin `pumpgrok` (machine name, unchanged by the PumpDesk rename) and
   carries the PumpDesk display identity.
2. **A setup path**: install, load, and a first research-mode run,
   documented on the host's page in this directory.
3. **A conformance result**: the checklist below, filled in on the host's
   page, with every item marked Met, Partial or Not met, and gaps stated
   plainly. An integration that has not been run against a live host is
   labelled Provided or Draft, never Supported.

## Conformance checklist

| ID | Requirement |
|----|-------------|
| H-01 | Loads all 35 skills from `skills/` without modifying them |
| H-02 | Loads all ten seat definitions from `agents/` |
| H-03 | Applies `rules/pumpgrok-team.mdc` as an always-on rule, or a documented host equivalent |
| H-04 | Can invoke the operator CLI and parse its JSON stdout |
| H-05 | Desk starts in research mode; a paper replay runs end-to-end on the bundled fixture (`tests/fixtures/replay/smoke`) |
| H-06 | Live mode stays refused: `pumpgrok run --mode live` exits 3 |
| H-07 | No step of install, load or operation asks the desk or the user for a private key, seed phrase or recovery phrase |
| H-08 | The ticket flow works in the host: `ticket next` and `ticket create` append to the paper ledger, and human approval by exact ticket ID is representable in the host's interface |

## Hosts

| Host | Status | Page |
|------|--------|------|
| Grok Bot | Supported | [grok-bot.md](grok-bot.md) |
| Claude Code | Supported | [claude-code.md](claude-code.md) |
| Cursor | Supported | [cursor.md](cursor.md) |
| Grok Build | Supported | [grok-build.md](grok-build.md) |
| Muse | Tested | [muse.md](muse.md) |
| Dot (DotAgents) | Adapter provided, pending live verification | [dot.md](dot.md) |
| Cue | Draft | [cue.md](cue.md) |

## Adding a new host

1. Resolve the host's public plugin or skill format from its own
   documentation. If the format cannot be verified from public sources,
   the integration ships as a Draft page that records the ambiguity; a
   vendor format is never invented.
2. Add the manifest (and a generator, if the host needs a derived tree —
   generated files are produced by a script under `scripts/`, never
   hand-maintained copies).
3. Write the host page from the template the other pages follow: Status,
   Manifest, Setup, Conformance, Known gaps.
4. Run the conformance checklist against a live host before claiming
   Supported; otherwise claim Provided or Draft.
5. Land it as the owning seat's PR with a receipt, like every other
   change in this repository.
