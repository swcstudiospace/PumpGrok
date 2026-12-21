# Host: Dot (DotAgents)

**Status: Adapter provided, pending live verification.** The adapter in
this repository is generated from DotAgents' published `.agents/`
protocol documentation (dotagents.app). It has not yet been run against
a live DotAgents install by the maintainers, so no conformance item is
marked Met; the desk will not claim Supported for a host it has not run.

## Manifest

DotAgents' open protocol reads a derived tree:

- Skills: `.agents/skills/<skill-id>/skill.md`, frontmatter `key: value`
  pairs carrying `kind`, `id`, `name` and `description`.
- Agents: `.agents/agents/<seat-id>/agent.md`, same frontmatter shape.

PumpDesk's canonical tree maps onto it directly: each `skills/<id>/`
becomes one `.agents/skills/<id>/`, and each seat file in `agents/`
becomes one `.agents/agents/<seat>/`. The derived tree is generated, not
hand-maintained:

```bash
python3 scripts/generate-dot-adapter.py          # regenerate .agents/
python3 scripts/generate-dot-adapter.py --check  # fail if .agents/ is stale
```

Each generated file carries the source frontmatter fields the protocol
needs and the full canonical body, so the desk a DotAgents user loads is
byte-for-byte the desk every other host loads.

## Setup

1. Clone this repository.
2. Confirm `.agents/` is fresh: `python3 scripts/generate-dot-adapter.py --check`.
3. Open the repository in DotAgents; the `.agents/` tree is the desk.
4. The operator CLI is a separate Python install (`uv sync`); DotAgents
   seats call it like any other host.

## Conformance

| ID | Result | Note |
|----|--------|------|
| H-01 | Expected | All 35 skills are generated into `.agents/skills/`; loading is DotAgents' side of the protocol |
| H-02 | Expected | All ten seats are generated into `.agents/agents/` |
| H-03 | Partial | The constitution travels inside every generated seat file (it is repeated verbatim there); DotAgents has no separate always-on rule file in the published protocol, so there is no `.agents/` rule artefact |
| H-04 | Expected | CLI invocation is a host capability question, not a format question |
| H-05 | Unverified | Replay runs wherever the CLI runs; not yet exercised under DotAgents |
| H-06 | Met by construction | The refusal lives in the desk's code, not the host |
| H-07 | Met by construction | No adapter file contains or requests key material |
| H-08 | Unverified | Ticket flow depends on the host session; not yet exercised |

## Known gaps

- Live verification against a DotAgents install is the outstanding step;
  this page will be updated with observed results, and the status raised
  only then.
- If the `.agents/` protocol grows a rules artefact, H-03 should be
  revisited.
