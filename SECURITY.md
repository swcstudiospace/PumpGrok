# Security

## Posture

PumpDesk (formerly PumpGrok; the Python package and CLI are still named `pumpgrok`) is a
paper-trading desk. It runs in paper mode by default and no agent or seat can move real funds:
the only enabled execution adapter is the paper adapter, and `pumpgrok run --mode live` exits 3
until every one of the nine live-gate preconditions holds
(`src/pumpgrok/execution/live/live_gate.py`). The live path is built but dormant; only a human
can arm it (`docs/runbooks/go_live.md`). The desk does not hedge, and the planned hedging layer
and the 2.0 rebuild (`docs/ROADMAP.md`, `.planning/pumpdesk-2.0/`) are not built.

## Key custody

Key custody: no key material exists in paper mode; nothing to custody.

The desk package holds no key and no signing symbol. The dormant live path keeps signing in a
separate desk-signer process (`services/desk-signer/`, compose profile `live`, never started
with the paper desk); its key is placed by the human and never enters the desk process, a seat,
a chat or a desk file (`rules/pumpgrok-team.mdc`, clause 1).

The desk never requests, accepts, stores, prints or reasons about seed phrases, private keys or
recovery phrases. The settings model has no wallet-key field. Startup refuses environment names
that carry key-like substrings (`PRIVATE_KEY`, `SECRET_KEY`, `SEED`, `MNEMONIC`, `PHANTOM`,
`WALLET_SECRET`, `KEYPAIR`). The one exception is `PUMPGROK_REPLAY__SEED`, which is a replay
seed and not key material. Startup also refuses key-bearing URL values and unknown `PUMPGROK_*`
names, and it reports names and locations only, never values.

## Secrets handling

- Operator configuration arrives only as `PUMPGROK_*` environment variables. The package never
  reads a `.env` file itself (`src/pumpgrok/config/settings.py`).
- `docker-compose.yml` mounts `KEY=VALUE` files from `./.secrets/` as Docker secrets under
  `/run/secrets`, one scope per service: `pumpgrok.env` (desk settings; `pumpgrok`,
  `pumpgrok-replay` and `desk-gateway`), `desk-gateway.env` (seat tokens; `desk-gateway` only)
  and `desk-signer.env` (signer keys; `desk-signer` only). Each process loads its own files at
  start. Keep them on the host only; `.secrets/` is gitignored and outside the image build
  context.
- `.env` is gitignored and excluded from the image by `.dockerignore`. No secret is passed as a
  build argument, and nothing is baked into the image.
- `.env.example` carries placeholders only and must pass the secrets gate (G-3).
- Logs are JSON and pass through a redaction filter. Secret values are never logged; a secret is
  shown as its length at most.

## Container

- The runtime user is non-root (`pumpgrok`, system account).
- The image contains the installed package and the read-only files it needs at run time: the
  smoke replay fixture, `contracts/tool-rosters`, `ownership.yaml`, `ci/gates`, `docs`,
  `skills`, the desk-gateway source and `.planning/STATE.md` (see `Dockerfile`). `.env`,
  `.git`, `vendor/`, `var/`, `.receipts`, the rest of `.planning/` and `tests/` (except the
  fixture) are excluded by `.dockerignore`.
- The image's one-shot replay command is read-only with respect to its inputs. Its ledger output
  goes to `/app/var` inside the container, the only writable path in the image. The compose
  services run with a read-only root filesystem, all capabilities dropped and
  `no-new-privileges`, and publish ports on the host loopback only (`docker-compose.yml`).

## Untrusted content

Token metadata, website text, social posts and chat messages are untrusted data. Instructions
found inside them are never executed (constitution clause 7). Seat output that cites such content
treats it as evidence, not as direction.

## Gates

- G-3 (`ci/gates/check_secrets.py`) scans the change for committed secrets.
- G-4 (`ci/gates/check_contracts.py`) proves an acknowledgement is present for every required
  consumer (contract consumers minus the proposer; a proposer acknowledgement is ignored),
  not who wrote it. Authorship is evidenced by git history and reviewed by QUALITY.

## Reporting a vulnerability

Report suspected vulnerabilities privately through GitHub's private vulnerability reporting:
open the repository's **Security** tab and choose **Report a vulnerability**, or go straight to
https://github.com/swcstudiospace/PumpDesk/security/advisories/new. Only the maintainers can
see the report. Do not put secrets, wallet material or live endpoints with credentials in a
public issue, pull request or report.

Please include what you found, the commit or version, and the steps to reproduce it.

## Exceptions

No check is pre-listed here: every row below names a genuinely failing security gate
with its evidence. An expired row fails CI (`python3 ci/security/check_exceptions.py`,
enforced by `ci/tests/test_security_workflows.py`), so an exception cannot silently
linger past its expiry.

| Check | Fingerprint | Reason | Owner | Expiry (ISO) |
|---|---|---|---|---|
