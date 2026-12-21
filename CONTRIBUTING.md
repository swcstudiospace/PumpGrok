# Contributing to PumpDesk

Thanks for helping improve the desk. PumpDesk is a ten-seat Solana memecoin
trading desk packaged as agent instructions, skills and read-only Python
helpers. Contributions are welcome from anyone: a new host adapter, a doc
fix, a skill improvement, a test, or a well-argued issue all count.

## Ground rules (the safety constitution is not negotiable)

- The helpers never sign or send, and no contribution may add a code path
  that moves real funds. Engagement levels are research and paper only.
- Never request, accept, store or commit private keys, seed phrases or
  recovery phrases. Secrets arrive via environment variables, referenced
  by name only.
- No return claims, in code, docs or marketing copy. Paper results are
  replayable records, not promises.
- No emoji in Markdown files. `scripts/check.sh` enforces this (ASCII
  only, including `.planning/`).
- New strategies, tools or signals must respect the manipulation
  boundary: detect and trade on observed public signals only; no
  coordinated buying, wash trades, volume generation or social posting.

## How work is organised: seats, ownership, gates

Every tracked path has exactly one owning seat in `ownership.yaml`
(last matching pattern wins; an unowned path fails gate G-1). Work lands
on a branch named `bot-0N-<seat>/<unit>` for the seat that owns the
paths you are changing, as one pull request per change unit, with a
verification receipt under `.receipts/<seat>/` (receipts are gitignored;
track yours with `git add -f`, and name it with the `v4-p` prefix so the
receipt allowlist admits it). A seat never approves its own work.

Read `AGENTS.md` and `docs/quality-gates.md` before your first edit:
gates G-1 to G-7 (plus the G-8 idle-desk check in CI) are required
status checks, and cross-seat changes follow
`docs/cross-bot-protocol.md`.

## Local verification

```bash
uv sync --frozen --group dev
make check          # lint, typecheck, test, audit: the canonical suite CI runs
./scripts/check.sh  # instruction-file lint, no network
python3 ci/gates/run_all.py --bot <your-seat> --base origin/main --receipt .receipts/<your-seat>/<your-receipt>.json --strict
```

No completion claim without a receipt: record the commands you ran and
their exit codes, and list what you did not verify.

## Good first issues

New to the desk? Look for issues labelled `good first issue`. Typical
starter work:

- Documentation fixes and host quickstart corrections.
- New host adapters built on the kit in `docs/hosts/` (Wave 3 of the
  PumpDesk OSS upgrade).
- Tests that pin existing behaviour in `tests/` for the seat that owns
  the module.
- Strategy documentation in `docs/strategies/` with replay evidence.

If a change crosses seats or touches a contract surface under
`contracts/`, open an issue first so the integrating seat can be
nominated before code is written.

## Pull requests

- One change unit per PR, from a `bot-0N-<seat>/<unit>` branch.
- Fill in the PR template: what changed, what deliberately did not, and
  the verification commands with exit codes.
- Red CI is fixed at the root cause. Checks are never weakened, skipped
  or bypassed to make a PR pass.

## Reporting bugs and requesting features

Use the issue templates. For anything security-relevant, follow
`SECURITY.md` instead of opening a public issue.
