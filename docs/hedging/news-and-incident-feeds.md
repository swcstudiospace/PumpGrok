# News, incident and listing-notice feeds: a survey for ROADMAP 2.3

Status: Research note for issue #265. Nothing here is built yet.

This note compares outside feeds that could serve
[ROADMAP.md section 2.3](../ROADMAP.md) ("News and information feeds"):
crypto news, exploit and incident trackers, Solana and infrastructure
status, exchange listing and delisting notices, regulators, and social
signals. For each it records coverage, how events arrive, what latency is
documented, cost, and what the provider's terms say about automated and
commercial use, storage and redistribution.

It is a research document only. It makes no claim that any feed improves
trading results. Prices and terms change; every row below is dated to the
day it was read, and anything not read is marked **not checked**.

## 1. What the desk ingests today

Short answer: no news, incident, listing-notice or regulator feed. The
social inputs that exist are narrow.

| Area | What exists | Where |
|------|-------------|-------|
| Allowed data sources | The `DataSource` protocol names five sources: `pumpfun_rest`, `pumpportal_ws`, `jupiter`, `solana_rpc`, `xai_grok` ("D8 sources only"). No news source is on the list. | `src/pumpgrok/core/datasource.py` (lines 42-50) |
| Market feeds | Read-only PumpPortal (token creation, migration) and Solana logs (pump program trades), with recording to `feed.jsonl`, a gap ledger and a dedup window. | `src/pumpgrok/datafeed/portal.py`, `datafeed/logs.py`, `datafeed/resync.py`, `replay/live_recorder.py` |
| Social links per token | The pump.fun coin row carries optional `twitter`, `telegram` and `website` links, read with HTTP GET only. | `src/pumpgrok/tools/social/client.py` (lines 20-39), `src/pumpgrok/engine/models.py` (lines 43-44) |
| Narrative scoring | An LLM prompt scores "community signals" from those link fields, not from fetched posts. | `src/pumpgrok/engine/agents/narrative.py` (lines 19-27, 62-63) |
| Social sentiment skill | Detection-only; "browser observation only, per `browser-ops`"; required data is `solana_rpc`; a score with missing sources is inadmissible. | `skills/social-sentiment/SKILL.md` (lines 8-12, 25, 39) |
| Required sites | X / Twitter is listed as a site the operator connects to by browser. | `skills/tool-connections/SKILL.md` (line 21) |
| Telegram | Outbound alerts only (Notifier sink, risk alert channel). Nothing is read from Telegram. | `src/pumpgrok/tools/notify/telegram.py`, `src/pumpgrok/risk/alert_channel.py` |

So section 2.3 starts from zero. The useful building blocks already on
`main` are the recorder (append-only frames with a hash), the injected
`Clock`, the gap ledger and dedup window in `datafeed/resync.py`, and the
`Freshness` / `Health` models in `core/datasource.py`. A news feed should
reuse them rather than add a second recording path.

## 2. How to read the tables

- **Delivery:** REST (poll), WS (websocket push), RSS/Atom, webhook,
  email/SMS, or web page only.
- **Latency:** only what a provider documents, or what a dated page shows.
  No independent latency measurement was found for any feed in this
  survey. Section 8 proposes how the desk should measure it.
- **Terms:** a summary of the provider's own terms page, not legal advice.
  "Not checked" means the page was not read or did not load.

## 3. Crypto news APIs

| Provider | Coverage | Delivery | Latency (documented) | Cost | Terms on automated / commercial use |
|----------|----------|----------|----------------------|------|-------------------------------------|
| CryptoPanic | Aggregated headlines from many crypto sites, with votes and currency tags. | REST (`/api/.../v2/posts/`), plus a `news/rss/` endpoint per a third-party SDK page. | Not documented on any page read. | **Not checked.** CryptoPanic's own API pages returned no body text. A third-party page (dlthub) says the free Developer plan ended in early 2026 and API access now needs a paid plan. Unverified. | **Not checked.** |
| CoinDesk Data (formerly CCData / CryptoCompare) | News plus market data. | REST. | Not documented on the licence page. | Paid in advance under a chosen plan (cl. 4.1); price list **not checked**. | Internal use only (cl. 2.1); no use "in connection with any commercial product or service"; no display or distribution (cl. 2.4); no indices or financial products (cl. 2.4.3); "not intended for trading purposes" (cl. 10.1.1); delete data on termination (cl. 11.5.3). |
| The Block News API | Headlines and articles from The Block, The Block Pro and research, filterable, up to 1,000 per request. | REST, "request-only" (no push). | Called "real-time" in the 2023 launch post; no figure. | Licences only for organisations with at least one The Block Pro subscription; price **not checked**. | **Not checked** (no public terms found). |
| Messari | News, token unlocks, fundraising. | REST. | Not documented. | News, unlocks and fundraising data are Enterprise only, by agreement (the page says to contact Blockworks). Global rate limit 200 req/min on Unpaid, Lite, Pro; 600 on Enterprise. Price **not checked**. | **Not checked.** |
| CoinGecko | Market data; no news endpoint confirmed. | REST. | n/a | **Not checked** (pricing page failed to load twice). | **Not checked.** |
| Publisher RSS (CoinDesk, The Block, Decrypt and others) | Each publisher's own headlines. | RSS. | None documented. | Free to fetch. | **Not checked** per publisher. CoinDesk's API licence above suggests its data is not licensed for trading use; RSS terms may differ. |

Takeaway: the large news-data licences (CoinDesk Data especially) are
written for internal research, not for feeding an automated trading
decision. A paid news feed should not be wired into the desk until its
licence has been read for trading use, storage, and the AGPL project's
habit of publishing replay data.

## 4. Exploit and incident trackers

| Source | Coverage | Delivery | Latency | Cost | Terms |
|--------|----------|----------|---------|------|-------|
| DefiLlama hacks (`/api/hacks`) | Hack records across chains. | REST. | Retrospective database; no figure. | Pro-only endpoint on `pro-api.llama.fi`; Pro API is $300/month per DefiLlama's API docs. Free API has 31 endpoints, hacks not among them. | Site terms: personal, non-commercial use (s.7); no commercial exploitation without written consent (s.8(10)); no republishing (s.8(7)); no mirroring (s.8(4)); no robots on the site (s.8(12)); liquidated damages up to USD 100,000 per violation (s.14). Separate Pro API terms **not checked**. |
| SlowMist Hacked | 2,400+ events; date, target, description, loss in USD, attack method, source link. Chain only inside free text. | Web page only. No API, RSS or download seen. | Event date is the incident date, entered later. | Free to view. | Only "All Rights Reserved" shown. No licence for automated use. |
| De.Fi REKT database | Hacks and scams with date, chain, funds lost/recovered, category, type, auditor. | Web UI. The De.Fi API help page lists the REKT database among API data. | Not documented. | API "fully free for all early adopters"; more credits by email, case by case. | **Not checked** (no formal API terms on the page read). |
| Rekt News | Long-form post-mortems. | RSS at `rekt.news/rss/feed.xml` (per feeder.co). | Days after an incident, by format. | Free. | **Not checked.** Feeder.co reported the feed had not posted in 9 months; unverified. |
| CertiK Alert | Exploit and phishing alerts. | X account (@CertiKAlert) and the Skynet dashboard; no API mentioned. | "Real time updates", no figure. | Free to view. | Inherits X API terms (section 7). |
| PeckShield (PeckShieldAlert) | Exploit alerts on X. | X account. | **Not checked.** | **Not checked.** | Inherits X API terms. |

A warning from the record: on 5 January 2024 CertiK's verified X account
was taken over and posted a fake "Uniswap Router re-entrancy" warning that
linked to a wallet drainer; it was deleted about 15 minutes later
(BleepingComputer). Security-firm alerts on social media are therefore
evidence, not ground truth. Under constitution clause 7 the desk would
never follow a link or instruction in one; it should also require a second,
independent source before an alert changes exposure.

Takeaway: the free trackers are good for **labelling history** (which
protocol was hit, when, how much) but are retrospective and mostly lack
licences for automated use. Fast exploit detection would come from X
alerts (paid, terms-bound) or from the desk's own on-chain reads (section 5).

## 5. Solana and infrastructure status

| Source | Coverage | Delivery | Latency | Cost | Terms |
|--------|----------|----------|---------|------|-------|
| status.solana.com | Mainnet Beta cluster, RPC nodes (US, EU, Asia), Explorer, solana.com. | Email, SMS, Slack, Atom and RSS. No webhook listed. | Human-posted; no figure. The 6 Feb 2024 outage lasted 4 h 46 min (Solana Foundation report); the report does not give the first status post time. | Free. | **Not checked.** |
| status.helius.dev | RPC, LaserStream, DAS, Enriched APIs, Webhooks, Trading and more. | Email, webhook, RSS/Atom, Slack (incident.io). | Human-posted; no figure. | Free. | **Not checked.** |
| Jito | Block engine, bundles. | No official status page found. | n/a | n/a | n/a |
| The desk's own RPC | Slot progress, RPC errors, program account changes (for example an upgrade of a program a position depends on, via the upgradeable loader's program-data account). | WS / RPC subscription, already used by `datafeed/logs.py`. | As fast as the desk's own RPC. | Existing RPC cost. | The RPC provider's terms, already accepted. |

Takeaway: status pages are cheap and safe to poll, but they lag a live
problem because people write them. The desk's existing breakers already
trip on a silent price feed (`src/pumpgrok/risk/breakers.py`,
`risk/feed_health.py`). Status pages are best used as **labels** that
explain a gap after the fact, and the 2.2 dependency graph should be fed
from the desk's own reads first.

## 6. Exchange listing and delisting notices

| Venue | Coverage | Delivery | Timestamps | Cost | Terms |
|-------|----------|----------|------------|------|-------|
| Binance | All English announcements, including listings and delistings (`catalogName`, e.g. "Delisting"). | WS `wss://api.binance.com/sapi/wss`, topic `com_announcement_en`. Needs an API key and HMAC signature; 5 messages/s; ping every 30 s; connections last 24 h. | `publishDate` in ms. | Free with a Binance account and key. | Binance API terms **not checked**. Binance warns of fake listing claims by impersonators; only the official channel counts. |
| Coinbase (spot) | "Markets Open" incidents per asset, staged: transfers, then auction, then full trading. | status.exchange.coinbase.com: email or SMS subscription; no RSS/Atom seen on the incident page. | Stage times on the page. Example: NEWT transfers 09:50 PDT, auction 11:49, full trading 12:01, 24 Jun 2025. | Free. | **Not checked.** |
| Coinbase (derivatives, ex-Deribit) | Platform announcements. | REST `public/get_announcements`, no auth. | `publication_timestamp` in ms. | Free. | **Not checked.** |
| Bybit | Announcements by type (e.g. `new_crypto`) and tag. | REST `GET /v5/announcements/index`. Auth not stated. | `dateTimestamp` is "the timestamp the author fills in"; `publishTime` also listed. | Free. | **Not checked.** |
| OKX | Announcements; changelog of 23 Oct 2025 mentions `pTime` and a new `businessPTime`. | REST (endpoint details **not checked**). | `pTime`, `businessPTime`. | Free. | **Not checked.** |
| KuCoin | Announcements incl. `delistings`. | REST `GET /api/ua/v1/market/announcement`, public. | `releaseTime` in ms; default search window one month. | Free; rate weight 20, public pool. | **Not checked.** |

Notes:

- Bybit's `dateTimestamp` is author-entered, so it can differ from when
  the notice was actually visible. OKX's separate `businessPTime` suggests
  the same issue. Section 8 treats provider timestamps as claims.
- The desk trades pump.fun tokens on Solana. A centralised-exchange
  listing is rare for those tokens; delistings and listings matter more
  for majors used in any future hedge (ROADMAP 2.4).

## 7. Regulators and social signals

| Source | Coverage | Delivery | Cost | Terms |
|--------|----------|----------|------|-------|
| SEC | Press releases, litigation releases, administrative proceedings, trading suspensions. | RSS: `sec.gov/rss/news/press.xml`, `/rss/litigation/litreleases.xml`, `/rss/litigation/admin.xml`, `/rss/litigation/suspensions.xml`. | Free. | Fair access: at most 10 requests/s, declare a user agent with a contact, no botnets; excess traffic is managed. |
| ASIC | Media releases. | Web page and social accounts; no RSS or email option shown on the media-releases page. | Free. | **Not checked.** |
| Other regulators (CFTC, FCA, MAS) | | | | **Not checked.** |
| X API | Posts, users. | REST; filtered stream **not checked**. | Pay per use: $0.005 per post read, $0.010 per user read; cap 3 million post reads per month, then Enterprise. No subscriptions per the pricing page. | Stored content must be kept in sync and deleted within 24 h of a request; redistribution mostly limited to post IDs (max 1.5 million IDs per entity per 30 days), up to 500 full objects per person per day by non-automated means. Developer Agreement clauses on trading use **not checked**. |
| Telegram | Public channels and groups. | MTProto API (user client) or Bot API. | API is free. | API terms: no actions on a user's behalf without consent (1.4); no use of Telegram data to train AI models (1.5); apps must disclose Telegram API use (2.2). Bot developer terms **not checked**. |
| Farcaster via Neynar | Casts and users. | REST; webhooks from the $9/month plan. | Free plan 200K compute units; $9, $49, $249 per month tiers. | Rate limits and commercial terms **not checked**. |
| Reddit | Subreddit posts and comments. | REST (OAuth). | Free tier for personal, non-commercial use; commercial access by contract. | Only a third-party summary was read (redditapis.com). It says commercial use needs approval, data retention beyond the approved use is barred, and new public access requests stop on 31 Oct 2026. Reddit's own Data API Terms **not checked**. |

Takeaway: X is the main real-time source for crypto incidents and
memecoin narrative, and the only one here with a clear self-serve price.
At $0.005 a post, 3 million reads a month would cost about $15,000; a
desk would need a tight query budget (a short list of security accounts
and token cashtags). The X deletion-sync rule also clashes with an
append-only replay record unless the record keeps post IDs and hashes,
not post text (section 8).

## 8. Timestamps and deduplication for replay without look-ahead

The desk already promises that every paper run replays from recorded data
with a matching hash. News and incident events must meet the same bar.
The rules below are a proposal.

### 8.1 Four times per event

| Field | Meaning | Source |
|-------|---------|--------|
| `event_at` | When the thing happened (exploit block time, listing time). | Provider claim or chain data. May be unknown. |
| `published_at` | When the provider says it published. | Provider claim (`publishDate`, `pTime`, `releaseTime`, RSS `pubDate`). |
| `seen_at` | When the desk's recorder first received the frame. | Desk clock (the injected `Clock`), UTC, ms. |
| `recorded_seq` | Position in the append-only recording. | Recorder. |

Backtests and replays may only release an event to a strategy at
`seen_at`. `event_at` and `published_at` are kept as evidence and for
latency study, never as the release time. This matters because:

- Hack databases record the **incident** date and are filled in later
  (SlowMist, De.Fi, DefiLlama). Replaying them at `event_at` leaks the
  future.
- Some exchange fields are author-entered (Bybit `dateTimestamp`) or
  revised (OKX `pTime` change).
- Feeds are polled; the poll interval is part of real latency.

### 8.2 Backfill is labelled, not mixed

Events fetched after the fact (for example a year of DefiLlama hacks) get
`seen_at` = the backfill time and a `backfilled = true` flag. They can
label history for research, but they must never count as promotion
evidence, which matches the existing rule that only recorded, complete,
gap-light data counts (`src/pumpgrok/backtest/grading.py`).

### 8.3 Deduplication in two layers

1. **Same source:** key on `(source, native_id)`, where `native_id` is the
   provider's own ID (X post ID, Binance title + `publishDate`, Coinbase
   incident ID). A changed body under the same key is a **revision**:
   append it as a new frame with its own `seen_at` and a `revision_of`
   pointer. Never overwrite.
2. **Across sources:** cluster frames that describe the same event, using
   normalised canonical URL, a title fingerprint (for example SimHash),
   and the tuple (entity, event type, `seen_at` bucket). The cluster keeps
   every member and its `seen_at`; the cluster's release time is the
   earliest member's `seen_at`. Clustering must run in replay exactly as
   it ran live, so its parameters belong in the run manifest.

The existing dedup window and gap ledger in `datafeed/resync.py` can carry
layer 1; a gap in a news feed should open a `GapEvent` like a market feed
gap does.

### 8.4 What is stored

- For sources whose terms bar storage or redistribution (X, CoinDesk
  Data, DefiLlama), the public replay record should hold only the ID, the
  four times, a content hash and the derived label (for example
  `exploit / protocol X / severity`). The full text, if kept at all, stays
  in a private store that honours deletion requests.
- For public-domain or openly licensed sources (SEC RSS), the full frame
  can be recorded.
- All feed text stays untrusted data under constitution clause 7, and
  every claim keeps its UTC time and source under clause 6, as ROADMAP 2.3
  already says.

### 8.5 Measuring latency

For each source, log `seen_at - published_at` and, where a chain or venue
time exists, `seen_at - event_at`. Report medians and tails per source
with the data window, as the desk's other reports do. Clock sync (NTP) on
the recording host should be checked and logged, since a skewed clock
corrupts every latency figure.

## 9. Comparison table

| Source | Type | Delivery | Free? | Self-serve price | Automated commercial use allowed? | Replay-safe storage? |
|--------|------|----------|-------|------------------|-----------------------------------|----------------------|
| CryptoPanic | News | REST, RSS | Not checked | Not checked | Not checked | Not checked |
| CoinDesk Data | News | REST | No | Not checked | No (internal, not for trading) | Delete on termination |
| The Block API | News | REST | No | Needs Pro sub | Not checked | Not checked |
| Messari | News | REST | No | Enterprise | Not checked | Not checked |
| DefiLlama hacks | Incidents | REST | No | $300/mo Pro | Site terms say no | No republishing |
| SlowMist Hacked | Incidents | Web | View only | n/a | No licence | No |
| De.Fi REKT | Incidents | Web, API | Early-adopter free | Case by case | Not checked | Not checked |
| CertiK / PeckShield on X | Alerts | X | Via X | X rates | X terms | IDs only |
| status.solana.com | Status | RSS, Atom | Yes | Free | Not checked | Not checked |
| status.helius.dev | Status | RSS, webhook | Yes | Free | Not checked | Not checked |
| Own RPC reads | On-chain | WS | Existing | Existing | Yes (own data) | Yes |
| Binance announcements | Listings | WS (key) | Yes | Free | Not checked | Not checked |
| Coinbase status | Listings | Email, SMS | Yes | Free | Not checked | Not checked |
| Bybit, OKX, KuCoin | Listings | REST | Yes | Free | Not checked | Not checked |
| SEC RSS | Regulator | RSS | Yes | Free | Yes, within fair access | Yes (US government work) |
| ASIC | Regulator | Web | Yes | Free | Not checked | Not checked |
| X API | Social | REST | No | $0.005/post | Policy read; trading clauses not checked | IDs + hashes only |
| Telegram API | Social | MTProto, Bot | Yes | Free | No AI training | Not checked |
| Neynar (Farcaster) | Social | REST, webhook | 200K CU | $9-$249/mo | Not checked | Not checked |
| Reddit | Social | REST | Non-commercial | By contract | Contract needed (third-party summary) | Limited (third-party summary) |

"US government work" for SEC RSS is the general position for US federal
publications; the SEC page itself was not read for a licence statement.

## 10. Recommended starting sets

### 10.1 Paper-only desk, zero budget

1. **Own on-chain reads** for dependency health (program upgrades, slot
   stalls, RPC errors) through the existing read-only boundary. No new
   licence.
2. **status.solana.com and status.helius.dev** RSS/Atom, polled every one
   to five minutes, as labels for gaps and breaker trips.
3. **Exchange announcement endpoints** that are public and keyless
   (KuCoin, Bybit, Coinbase derivatives) plus the Binance websocket if the
   maintainer accepts holding a read-only Binance key. Read each venue's
   API terms first.
4. **SEC RSS** within the fair-access rules.
5. **Incident history** from SlowMist and De.Fi for research labelling
   only, entered by hand or through an approved API, never scraped and
   never as promotion evidence.

No news API is recommended at zero budget: the free options either ended
(CryptoPanic, unverified) or were not checked.

### 10.2 Small budget (tens to a few hundred dollars a month)

Everything above, plus:

1. **X API, pay per use**, capped by a monthly read budget, following a
   fixed list of security-alert accounts and the cashtags of open
   positions. Store IDs, times and hashes only.
2. **A news API whose licence allows automated trading use.** None of the
   ones read here clearly does. CryptoPanic's paid plans are the first to
   check because of price and focus; CoinDesk Data's licence as read rules
   it out for this use.
3. **Neynar Starter ($9/month)** only if Farcaster narrative proves useful
   in research.

DefiLlama Pro ($300/month) is not recommended until its Pro API terms
are read: its site terms forbid commercial exploitation and republishing.

## 11. Gaps

- No measured latency for any source. Section 8.5 proposes the method.
- No terms were confirmed for CryptoPanic, CoinGecko, The Block, Messari,
  any exchange API, Helius or Solana status pages, Neynar, PeckShield, or
  Reddit (official page).
- No official Jito status page was found.
- No machine-readable feed was found for ASIC, SlowMist or CertiK.
- Hack trackers are retrospective; none offers a documented real-time
  push with a licence for automated use.
- pump.fun's own notices (program changes, venue incidents) were not
  surveyed.

## 12. Open questions for the maintainer

1. Does the desk accept a read-only Binance API key for the announcement
   websocket, given the signer and key-handling rules elsewhere?
2. What monthly cap should apply to X reads, and who approves raising it?
3. Should the public replay record ever hold third-party text, or only
   IDs, times, hashes and derived labels?
4. Does adding a news source require extending the D8 source list in
   `core/datasource.py`, and through which review?
5. Is legal review needed for any paid licence before use, as with the
   profit-share item in ROADMAP 3.1?
6. Should an incident alert ever change exposure on one source, or always
   need two independent sources?

## 13. Sources

All pages read 2026-12-23 (Sydney date). The fetch tool served some pages
from its own cache; where it gave a cache date, it is noted.

- PumpDesk ROADMAP 2.3 and repository files: as cited in section 1, from
  the checkout of `swcstudiospace/PumpDesk`.
- CryptoPanic API: https://cryptopanic.com/developers/api/ (no body text
  returned) and https://cryptopanic.com/developers/api/about (same).
- dlthub CryptoPanic page (third party): https://dlthub.com/context/source/cryptopanic
- CoinDesk Data API licence: https://data.coindesk.com/api-licence-agreement
- The Block News API launch post: https://www.theblock.co/post/232778/the-block-unveils-real-time-news-api-for-seamless-integration-of-its-sector-specific-coverage-of-crypto-and-digital-assets (cache 2026-11-16)
- Messari API permissions: https://docs.messari.io/api-reference/permissions
- CoinGecko pricing: https://www.coingecko.com/en/api/pricing (failed to load)
- DefiLlama API docs: https://api-docs.defillama.com/llms.txt (cache 2026-12-21)
- DefiLlama terms: https://defillama.com/terms (cache 2026-12-21)
- SlowMist Hacked: https://hacked.slowmist.io/ (cache 2026-12-22)
- De.Fi API help: https://intercom.help/defi/en/articles/8286646-introduction-to-de-fi-api-how-to-access-it-pricing
- De.Fi REKT database docs: https://docs.de.fi/audits/rekt-database (cache 2026-12-22)
- Rekt News feed listing (third party): https://feeder.co/discover/7ac8531175/rekt-news
- CertiK alert channels: https://www.certik.com/blog/top-tips-for-keeping-up-with-the-latest-crypto-security-events
- CertiK X account takeover: https://www.bleepingcomputer.com/news/security/web3-security-firm-certiks-x-account-hacked-to-push-crypto-drainer/
- Solana status: https://status.solana.com/ (cache 2026-12-22)
- Solana network performance report, March 2024: https://solana.com/news/network-performance-report-march-2024
- Helius status docs and page: https://www.helius.dev/docs/support/status-page.md and https://status.helius.dev/
- Binance announcement websocket: https://developers.binance.com/docs/cms/announcement and https://developers.binance.com/en/docs/products/announcements/general-info (cache 2026-12-22)
- Binance listing impersonation notice: https://www.binance.com/en/support/announcement/305c55a531004eb094b838ba7740c98a (title only, from search)
- Coinbase Exchange status, NEWT listing: https://status.exchange.coinbase.com/incidents/2qm17lbhvmss (cache 2026-12-10)
- Coinbase derivatives announcements: https://docs.cdp.coinbase.com/api-reference/account-management/public-get_announcements.md (cache 2026-10-26)
- Bybit announcements: https://bybit-exchange.github.io/docs/v5/announcement (cache 2026-12-22)
- OKX changelog: https://www.okx.com/docs-v5/log_en (cache 2026-12-22; first 100,000 characters read)
- KuCoin announcements: https://www.kucoin.com/docs-new/rest/ua/get-announcements (cache 2026-12-22)
- SEC RSS list: https://www.sec.gov/about/secrss.shtml (cache 2026-12-15)
- SEC fair access: https://www.sec.gov/os/accessing-edgar-data (cache 2026-12-20)
- ASIC media releases: https://asic.gov.au/newsroom/media-releases/
- X API pricing: https://docs.x.com/x-api/getting-started/pricing
- X developer policy: https://docs.x.com/developer-terms/policy.md (cache 2026-10-28)
- Telegram API terms: https://core.telegram.org/api/terms.md (cache 2026-12-21)
- Neynar pricing: https://neynar.com/pricing
- Reddit commercial-use summary (third party): https://www.redditapis.com/blogs/reddit-api-commercial-use-licensing-explained-2026 (cache 2026-12-21)
