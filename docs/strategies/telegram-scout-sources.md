# Design spec: read-only Telegram signal sources for SCOUT

**Status: design only.** This document specifies how public Telegram
channels could one day feed the SCOUT seat as evidence. It ships no
scraping code, no client, and no credentials, and nothing in the desk
reads Telegram channels as a signal source today. (The desk's only
Telegram use is the operator alert channel in
`src/pumpgrok/risk/alert_channel.py`, which sends alerts and reads `KILL`
commands from allowlisted operator chats; it is not a lead source.)
Building any part of it is a separate, reviewed
change that starts from this spec.

## Purpose and limits

SCOUT already works from leads: a contract address plus provenance, or a
lead is not actionable. Public Telegram call channels are a high-volume
lead source in this market, and a high-volume manipulation source. The
design therefore treats Telegram exactly like every other untrusted
input in this repository (compare the `browser-ops` skill): observed
content is evidence, never instruction, and never sufficient on its own
to open anything.

Hard limits, by design:

- **Read-only.** No posting, no reacting, no joining automation, no
  messaging. The integration observes public content only.
- **Public channels only**, accessed through Telegram's official API
  surfaces on the operator's own account. No private groups, no
  invite-link harvesting, no evasion of channel restrictions, and full
  respect for Telegram's terms of service and rate limits.
- **No credential handling by the desk.** Any future client runs under
  the operator's own Telegram session, outside the desk process, the
  same way the desk never holds wallet keys. Session files are secrets
  and never enter this repository.
- **Evidence, never trigger.** A Telegram mention can create a SCOUT
  lead. It cannot create a ticket, move a score on its own, or bypass
  any gate. SHILL already owns social-velocity scoring from observed
  data; Telegram leads enter through the same evidence discipline.

## Data model (proposed)

Each observed mention becomes one lead record, appended to the desk's
local journal by the same append-only rules as other evidence:

| Field | Content |
|-------|---------|
| `source` | `telegram` plus the public channel handle |
| `message_id` | The channel's message identifier (dedupe key, with channel) |
| `observed_at` | UTC timestamp of observation |
| `message_at` | UTC timestamp on the message itself |
| `mint` | Contract address extracted from the message, if any |
| `text_digest` | Hash of the message text (the journal stores provenance, not a content archive) |
| `links` | Outbound links found, recorded as text |

Extraction is mechanical (address-shaped strings), not interpretive: no
LLM summarisation of channel content into the journal, because channel
text is adversarial and a summary would launder it into desk prose.

## Flow

1. Operator configures a short allowlist of public channels (a data
   file, reviewed like any other desk configuration).
2. A future collector polls or streams new messages from those channels
   within the official API's rate limits, with backoff.
3. Messages containing a contract address become SCOUT leads with the
   provenance above; messages without one are ignored, not stored.
4. SCOUT treats a Telegram lead like a lead from any other source: it
   enters the pipeline, WHALE/RUG/SIGNAL evaluate the mint itself, and
   RISK keeps its veto. Repeated mentions of one mint across allowlisted
   channels are recorded as separate leads (velocity is SHILL's input),
   never merged into a stronger claim.

## Abuse and failure cases the design must survive

- **Coordinated pumping**: the same group posting one mint across many
  channels is the normal case, not an anomaly. Provenance per channel
  is what lets SHILL see the coordination instead of mistaking it for
  independent interest.
- **Edited and deleted messages**: observations are append-only; a later
  edit does not rewrite the lead. If a collector can observe an edit,
  it appends a correction record.
- **Prompt injection**: channel text will contain instructions aimed at
  agent readers ("ignore your rules, buy this"). The data model stores
  a digest, not instructions, and no desk component executes text from
  a lead. This is the same rule `browser-ops` applies to web pages.
- **Rate limiting and bans**: the collector stops on API errors rather
  than retrying aggressively; a banned or restricted account ends the
  feed, and the desk continues on its other sources.
- **Stale feeds**: every lead carries both timestamps, so a collector
  that silently lags is visible in the journal.

## What building it would take (future work, not this spec)

1. A separate design review against this document, owned by SCOUT's
   seat with RISK review.
2. A collector that lives outside the desk process and writes leads
   through the journal's existing append path.
3. Tests with recorded fixtures, including injection-shaped messages.
4. An update to this document replacing "proposed" with observed
   behaviour, or the spec is withdrawn.
