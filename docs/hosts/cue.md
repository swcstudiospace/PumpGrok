# Host: Cue

**Status: Draft.** This page records an unresolved ambiguity honestly
rather than shipping an invented integration.

## The ambiguity

"Cue" names more than one project in the agent-skills space, and no
single canonical Cue plugin-manifest format could be verified from
public sources at the time of writing (2026-12-21):

- `opencue/skills` — a library of skills in the standard `SKILL.md`
  format (frontmatter `name`, `description`, `allowed-tools`,
  `category`).
- `cue-skills` (PyPI) — a skill-injection tool that reads standard agent
  skill folders and injects skills into a session according to rules in
  `~/.cue/rules.yaml` and a project-level `<root>/.cue/rules.yaml`.

Neither source publishes a host plugin manifest for third-party desks,
so there is nothing truthful to generate a manifest from yet.

## What already works under either interpretation

PumpDesk's `skills/` tree is already in the standard `SKILL.md` format
both projects consume: every skill carries `name` and `description`
frontmatter, and the bodies follow the L1 summary / L2 method shape. A
Cue user can point either tool at `skills/` today without any adapter.

`cue-rules.example.yaml` in this directory is a starting point for the
`cue-skills` interpretation: it lists the desk constitution skills to
inject first. It is an example, not a verified configuration — its
schema follows the `cue-skills` project's published description and has
not been validated against a live install.

## What is needed to finish this integration

1. Identify which Cue project (or another one entirely) the integration
   should target, from the project's own current documentation.
2. Verify the rules or manifest format against that documentation and a
   live install.
3. Generate or write the artefact, fill in the conformance checklist,
   and only then raise this page from Draft.

Until step 1 is answered, this page is the deliverable: a desk that
already speaks the standard skill format, and an honest record of what
is not yet known.
