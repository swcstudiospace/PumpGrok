# Discord paper-report bot: design

Status: Proposed design for issue #269. Nothing here is built yet.

This page describes a one-way, read-only poster that shares the desk's
paper reports in the planned community Discord
([COMMUNITY.md](../../COMMUNITY.md), [ROADMAP.md](../ROADMAP.md) section 3,
"Community space"). It is a design document only. It adds no code, no
settings and no Discord server.

## 1. Purpose

- Let the community see how the desk behaves on paper: what it traded,
  what it refused, what it lost, when its safety limits stopped it, and
  why the live gate is still closed.
- Show evidence in the same shape the desk already uses for its own
  reviews (data window, trial count, drawdown, losses), as COMMUNITY.md
  asks: "Share evidence ..., not promises."
- Keep the bot so small and so cut off from the desk that a leaked
  secret or a hostile Discord user cannot touch money, keys or desk state.

## 2. Non-goals

- No trading, no order or approval commands, no hedging actions.
- No answering questions, no chat, no moderation, no slash commands.
- No live-trading reports. The desk refuses live mode today
  (`pumpgrok run --mode live` exits 3, ROADMAP.md section 1), so there
  is nothing live to report. If that changes, a new design review is
  needed before anything live is posted.
- No strategy-follow or profit-share features. ROADMAP.md section 3.1 is
  "Under review" and waits on legal advice; this bot must not become its
  "front door".
- No token calls, no mint addresses, no "what the desk is buying now".

## 3. What the desk produces today

The bot may only use reports that exist. These are the sources found in
the code on `main` (paths relative to the repository root).

| Source | Produced by | Where it lands | Fields |
|--------|-------------|----------------|--------|
| Daily paper report | `pumpgrok report --daily [--day] [--out PATH]` -> `render_daily` (`src/pumpgrok/reporting/render.py`, built by `reporting/daily.py`) | stdout, plus `--out` file if given | Title `# PumpGrok paper report - daily - <day> (UTC)`; mode line (mode, autonomy, ledger id, seq, equity); `## Summary` (trades, closed, win rate, realized and unrealized PnL in SOL, venue and network fees, equity start and end, `max drawdown`, `daily loss`, `halt at`); `## Trades`; `## Open positions`; `## Rejected signals`; `## Safety outcomes` (CLEAR, CONDITIONAL, KILL, BLIND counts); `## Risk events`; `## Approvals`; `## Bot health`; `## Data freshness`; `## Live gate` (pointer to weekly); `## Unverified`; optional `## Per-strategy` (`reporting/strategy_section.py`) |
| Weekly paper report | `pumpgrok report --weekly [--week] [--out PATH]` -> `render_weekly` (`reporting/weekly.py`) | stdout, plus `--out` file | Same as daily over the ISO week, plus `## Per day` (fills, closed, rejected, events per day) and `## Live gate` (each of the nine preconditions as `<n> <id> \| OK or unmet \| <reason>`) |
| Short desk rollup | `journal.render_report` tool (`src/pumpgrok/tools/journal/render_report.py`), run every 300 s by the event-mode journal seat `bot-09-journal` (`supervisor/scheduler/event_cycles_aux.py`) | `var/reports/report-<period>-<day>.md` | `# Desk report (<period>, <day>)`; trades, closed, realised PnL (lamports), fees, open positions, rejected signals, halts, max drawdown fraction, delivery |
| Safety events | Ledger rows `HaltSet`, `HaltCleared`, `KillSwitchSet`, `KillSwitchCleared`, `BreakerTripped`, `BreakerReset`, `Escalation` (`src/pumpgrok/ledger/events.py`) | Ledger only; listed in the daily `## Risk events` as `<type> <ts> <correlation_id>`; relayed to `notify.alert` by `supervisor/seat_relay.py` | `HaltSet.reason` is one of `daily_loss`, `drawdown`, `ledger_inconsistent`, `manual`; `BreakerTripped.breaker` is `data_stale`, `loss_velocity` or `exec_errors` |
| Strategy stage changes | Ledger row `PromotionStageSet` (`ledger/events.py`, written by `promotion/stages.py`) | Ledger only | `strategy_id`, `from_stage`, `to_stage`, `decision`, `by`, `paper_window_start`, `evidence_hash` |

The documented schedule is daily at 00:05 UTC and weekly on Monday at
00:15 UTC (`docs/RISK_POLICY.md`, `docs/TOOL_CATALOG.md`,
`agents/journal.md`). In Sydney summer time that is 11:05 AEDT and
Monday 11:15 AEDT.

### 3.1 Report gaps found

1. **No scheduled job writes the full reports to a file.** The 00:05Z and
   Monday 00:15Z runs are documented, but `hermes/cron/jobs.yaml` has no
   such job (its `chief-journal-rollup` is disabled), and
   `pumpgrok report` only writes a file when `--out` is given. The
   `Makefile` `report` target prints to stdout.
2. **Path mismatch.** `docs/RISK_POLICY.md` names
   `var/reports/daily-YYYY-MM-DD.md`; the tool writes
   `var/reports/report-daily-YYYY-MM-DD.md`, and in the short format, not
   the full `render_daily` format.
3. **The short rollup counts the whole ledger, not the day.**
   `run_render_report` loops over every event with no date filter for
   trades, closed, realised, fees, rejected and halts (only drawdown is
   windowed), so a file titled "daily" holds lifetime totals. The bot
   must not use it until that is fixed.
4. **Stage changes are not in any report.** `PromotionStageSet` rows are
   not rendered by the daily or weekly report (they are not in
   `_risk_events` in `reporting/daily.py`). `StrategyKillSet` and
   `StrategyKillCleared` are missing too.
5. **Risk events lack reasons.** The daily `## Risk events` line is
   `<type> <ts> <correlation_id>` only; the halt `reason` and breaker name
   are in the ledger row but not in the report.
6. **No public, sanitised report exists.** Today's reports carry mint
   addresses, ticket ids, correlation ids and approver names
   (`ApprovalRecorded kind=... by=human:<name>`), none of which belong in
   a public channel.
7. **No machine-readable report.** Reports are ASCII markdown only; the
   bot would have to parse text. A small JSON sibling would be safer.

## 4. Architecture options

**Option A: incoming webhook (recommended).** A Discord channel webhook
is a URL that accepts posts. Discord's docs say webhooks "do not require
a bot user or authentication to use"; the token in the URL is the only
credential. What it can do: post to its one channel, edit or delete its
own messages, rename itself, or delete itself. It cannot read the
channel, see members, send direct messages, or receive commands
(source: Discord Webhook Resource, read 2026-12-23).

**Option B: bot user.** A Discord application with a bot token, invited
with permissions such as Send Messages. It needs a long-lived token
whose power depends on the permissions granted (Discord: a "compromised
token can cause severe damage"), and it can be extended later with
slash commands, gateway intents and DMs, which is exactly the surface
this bot must never have.

| | A: webhook | B: bot user |
|---|---|---|
| Credential | One URL, one channel | Bot token, every server it joins |
| Can read messages | No | Yes, with intents |
| Can receive commands or DMs | No | Yes |
| Can be widened by a later change | Not without a new design | Yes, quietly |
| Leak impact | Spam in one channel until the URL is deleted | Depends on granted permissions |

**Recommendation: Option A.** It is the least-privilege choice and needs
no gateway connection, no intents and no Discord permissions on our
side. Option B is rejected for this issue. If a later feature needs a bot
user, it gets its own issue and design review.

## 5. How it is put together

```
 desk host
 +-----------------------------------------------+
 | pumpgrok report --daily/--weekly --out ...    |   reads ledger read-only
 |        |                                      |   (sqlite mode=ro)
 |        v                                      |
 | publisher: sanitise -> public report JSON     |   allowlisted fields only
 |        |   var/publish/public-<period>-<day>.json
 +--------|--------------------------------------+
          v  (one file, read-only to the poster)
 +-----------------------------------------------+
 | poster: template -> content filter -> POST    |   own system user,
 |   reads public JSON + webhook URL only        |   no ledger, no keys
 +-----------------------------------------------+
          v
   Discord channel webhook (#paper-reports)
```

- **Publisher.** Runs the existing CLI with `--out`, then writes a public
  JSON file holding only allowlisted fields (section 6). Every other field
  is dropped by default, so a new report field never leaks by accident.
- **Poster.** A separate process and system user. It can read only the
  `var/publish/` folder and its own secret. It has no ledger path, no
  signer, no RPC endpoint, no model keys and no Hermes profile.
- **Not a desk tool.** The poster must not live under
  `src/pumpgrok/tools/` or be registered in the tool catalog or a seat
  roster. `tests/safety/test_no_manipulation_tools.py` forbids posting
  stems and Discord endpoints there, and that guard stays as it is. The
  poster would live as its own small service (for example
  `services/discord-reporter/`) that no agent seat can call.
- Reusing the desk's `Notifier` webhook sink was considered and rejected:
  it runs inside the desk process, its payload shape is not Discord's,
  and pointing it at Discord would break the guard above.

## 6. What is posted

Four message kinds, all to one channel, all as embeds with
`allowed_mentions` set to `{"parse": []}` so nobody is ever pinged.

| Kind | Source | When |
|------|--------|------|
| Daily paper summary | `render_daily` | Once a day after the 00:05Z report |
| Weekly paper report | `render_weekly` | Monday after the 00:15Z report |
| Strategy stage change | `PromotionStageSet` (gap 4) | Batched into the next daily post |
| Safety halt | `HaltSet`, `KillSwitchSet`, `BreakerTripped`, `HaltCleared` (gaps 4, 5) | In the next daily post; near real time only once a published halt file exists |

Allowed fields: report day or week, mode, trades, closed, win rate with
its closed count, realized and unrealized paper PnL in SOL, fees, max
drawdown, daily loss and its halt limit, rejected-signal counts by
reason, safety-outcome counts, risk-event types and times, bot-health
summary, data-freshness lines, live-gate lines, the `## Unverified`
lines, per-strategy rows (strategy id, net SOL, win rate, trips), and per
day rows.

Dropped fields: mint addresses, ticket ids, correlation ids, ledger id
and seq, open-position table, approver names, equity in SOL, and the
"equity % since start" figure (the field closest to a return headline).

### 6.1 Template (all numbers are made-up examples)

```
Title:  PumpDesk paper report - daily - 2026-01-15 (UTC)   [EXAMPLE]
Mode:   paper (simulated, no real funds)
Trades: 12 fills, 5 closed (win rate 2 of 5)                [EXAMPLE]
Paper PnL: realized -0.042000000 SOL, unrealized 0.003000000 SOL  [EXAMPLE]
Fees:   venue 0.006000000 SOL, network not tracked          [EXAMPLE]
Max drawdown: 3.10 % | daily loss: 1.20 % (halt at 5.00 %)  [EXAMPLE]
Refused: 31 signals (KILL 18, BLIND 4)                      [EXAMPLE]
Safety: BreakerTripped data_stale 04:12Z, BreakerReset 04:20Z  [EXAMPLE]
Live gate: closed (see weekly report)
Unverified: none
---
Paper trading only: simulated trades, no real money. Not financial
advice. Past paper results say nothing about future results. PumpDesk
never asks for keys, seed phrases or payments.
```

A stage change line reads, for example, `Stage: strategy example-momo
BACKTEST -> PAPER (gate) [EXAMPLE]`. A halt line reads `Halt: daily_loss
at 13:40Z, trading stopped until a human clears it [EXAMPLE]`.

The disclaimer above is fixed text in the embed footer of every message.
The poster refuses to send any message without it.

## 7. Schedule and rate limits

- At most one daily post, one weekly post, and one halt post per 10
  minutes; a hard cap of 20 posts per UTC day. Anything over the cap is
  dropped and logged, never queued forever.
- Messages stay inside Discord's limits: content up to 2000 characters;
  up to 10 embeds; embed title 256, description 4096, up to 25 fields
  (name 256, value 1024), footer 2048; all embed text in one message up to
  6000 characters (Message Resource, read 2026-12-23). The poster checks
  the budget before sending and trims sections, never the disclaimer.
- Discord rate limits are per route and change; Discord says they
  "should not be hard coded". The poster reads `X-RateLimit-*` headers and
  on HTTP 429 waits `retry_after` before one retry (Rate Limits, read
  2026-12-23).
- Posts use `?wait=true` so a failed post is reported, not silently lost.
- A missed day is posted as "report missed", never backfilled with made
  up figures (matches `skills/daily-report/SKILL.md`).

## 8. The hard "never" list and how each is enforced

| Never | Enforced by |
|-------|-------------|
| Hold keys or touch a wallet | Poster runs as its own user with no read access to the signer, `.env`, Hermes profiles or ledger. Its only secret is the webhook URL. `scripts/hermes-bootstrap.sh` already refuses `DISCORD_TOKEN` and wallet variables in agent environments. |
| Place trades or send order commands | Webhook cannot receive messages; poster has no network route to the desk gateway, signer or RPC; poster code imports nothing from `pumpgrok.execution` or `pumpgrok.ledger` (checked by a test). |
| Slash commands or anything that changes desk state | No bot user, no application commands, no interactions endpoint. |
| Return claims or projected profits | Only past paper figures from allowlisted fields; no percentage-gain headline; the fixed disclaimer; the content filter below. |
| Personal data | Allowlist drops approver names, tickets and ids; filter blocks `human:` tokens and email-like strings. |
| DMs soliciting money | Webhooks cannot send DMs; filter blocks payment and "DM me" wording. |
| Links to sign wallets or connect wallets | Only one link is allowed, the GitHub repository; every other URL blocks the message. |
| Tokens to buy | Mint addresses dropped; filter blocks any base58 string of 32 to 44 characters. |
| Pings | `allowed_mentions` `{"parse": []}`; filter blocks `@everyone`, `@here` and `<@` mention syntax. |

**Outbound content filter.** The last step before every send. It checks
all rendered text except the fixed disclaimer (which is checked
separately for an exact match, since it names keys and payments in order
to warn about them). Terms match as whole words, case ignored. It blocks
the message (no partial send) when it finds:

- return words: guaranteed, risk-free, profit(s) as a promise, APY, APR,
  ROI, "x10", "100x", moon, "to the moon", passive income;
- calls to act: buy now, ape, entry, target price, presale, airdrop, whitelist;
- custody words: seed phrase, private key, recovery phrase, connect
  wallet, sign transaction, send SOL;
- solicitation: "DM me", "send to", donate, pay;
- any URL other than `https://github.com/swcstudiospace/PumpDesk`;
- base58 address-like strings, mention syntax, non-ASCII bytes (the
  reports are ASCII-only already, `assert_ascii` in `render.py`);
- a missing or altered disclaimer.

The list lives in a versioned file under review like any other code. A
blocked message is logged with the matched rule (not the text) and the
maintainer is told through the existing operator channel.

## 9. Where it runs and how the secret is kept

- Runs on the desk host as a systemd timer and service with its own
  system user, `NoNewPrivileges`, a read-only file system except its log
  folder, and network egress limited to Discord's API.
- The webhook URL is stored only in a root-owned credential file passed
  in with systemd `LoadCredential`, readable by the poster alone. It is
  never in the repository, `.env`, `settings.toml`, Hermes profiles,
  CI variables or logs. Logs show the webhook id at most, never the
  token, as `tools/notify/webhook.py` already does for its sink.
- The Discord server side: only server admins hold Manage Webhooks; the
  `#paper-reports` channel is read-only for members, so nobody can
  answer "inside" a report thread with a scam that looks official.

## 10. Failure and abuse handling

- **Report missing or unparseable:** post "report missed for <day>" once,
  with the disclaimer; do not guess figures.
- **HTTP 429:** wait `retry_after`, retry once, then drop and log.
- **HTTP 401, 403 or 404:** stop posting at once and alert the
  maintainer. Discord says to stop using a webhook that returns 404.
- **Webhook leaked:** delete the webhook in Discord, create a new one,
  replace the credential file. Discord notes a leaked URL mostly allows
  spam, which is why the channel stays read-only and members are told
  the bot never asks for anything.
- **Impersonation:** pin a message saying the bot only posts reports,
  never DMs, and never asks for keys or money; moderators remove look-alike
  accounts. Matches the "Never share keys" rule in COMMUNITY.md.
- **Desk halted or kill switch on:** the bot keeps posting reports; halts
  are reported, never hidden.
- **Filter false positive:** the message is held and the maintainer
  decides; the filter is never bypassed by hand for one message.

## 11. Testing plan

- Golden tests: build the public JSON and the Discord payload from the
  fixture ledgers already used for report snapshots, and compare to
  checked-in expected output.
- Allowlist test: a report with every field filled produces a public
  JSON with only allowlisted keys; a new unknown field is dropped.
- Filter tests: a corpus of banned phrases, URLs, base58 strings and
  mentions each blocks a message; a clean report passes.
- Budget test: the largest fixture report stays under 6000 embed
  characters and 10 embeds, with the disclaimer intact.
- Isolation tests: the poster imports nothing from `pumpgrok.ledger`,
  `pumpgrok.execution` or the signer; `test_no_manipulation_tools.py`
  still passes unchanged.
- HTTP tests against a local fake server: 200, 429 with `retry_after`,
  401, 404 and timeouts.
- A dry-run mode that writes the payload to a file instead of sending;
  the first two weeks run in dry run and are reviewed before the real
  channel is switched on.

## 12. Open questions

1. Mirror to Telegram? The desk already notifies the operator on
   Telegram (`chief-pickup` in `hermes/cron/jobs.yaml`). A public
   community channel would be a second, separate sink with the same rules.
2. Should per-strategy paper PnL be posted, or only counts and drawdown
   until strategies have graded evidence?
3. Who owns fixing gaps 1 to 7, and should the published JSON be a desk
   report format in its own right?
4. Should halts post in near real time, or only in the daily summary?
5. Does the disclaimer wording need legal review before the server
   opens, as section 3.1 of the roadmap needs for profit share?
6. Retention: should old report messages be deleted after a period?

## 13. Sources

Discord pages, read 2026-12-23:

- Webhook Resource: https://docs.discord.com/developers/resources/webhook
- Message Resource (content and embed limits, allowed mentions):
  https://docs.discord.com/developers/resources/message
- Rate Limits: https://docs.discord.com/developers/topics/rate-limits
- Gateway (privileged intents: Guild Presences, Guild Members, Message
  Content): https://docs.discord.com/developers/events/gateway
- Using Webhooks and Embeds (leak impact, bot token risk):
  https://discord.com/safety/using-webhooks-and-embeds
- Discord Developer Policy (no financial scams or illegal gambling; no
  soliciting credentials; no profiling users; no sending financial
  information): https://support-dev.discord.com/hc/en-us/articles/8563934450327-Discord-Developer-Policy
  (it does not mention crypto or financial advice by name)
- Discord Developer Terms of Service: not checked.
