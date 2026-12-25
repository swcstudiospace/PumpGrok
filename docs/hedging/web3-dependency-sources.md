# Web3 dependency data sources for Solana tokens

Status: Research note for issue #264. Nothing here is built yet.

This note catalogues data sources for [ROADMAP.md](../ROADMAP.md)
section 2.2, "Underlying and Web3 dependency data". For each source it
records what dependency the source exposes, how to reach it, its access
terms, how fresh the data is, and whether the desk already touches it.

It is a research document only. It recommends nothing for live trading,
makes no claim about returns, and adds no code or configuration.

## How to read this note

- **Read date.** Every provider page was read on 2026-12-23 (Sydney
  time). For a few pages the fetch tool served a stored copy; where it
  gave that copy's date, the row says so.
- **Terms.** "Not checked" means the provider's own terms page could not
  be found or read. A free tier is not the same as permission for
  automated or commercial use; where the terms say something about that,
  the row quotes it.
- **Prices.** Prices are copied from the provider's own pricing page as
  read. Where a pricing page could not be read, the row says so. Prices
  change; recheck before any spend.
- **Desk uses it?** "Yes" means the current code calls it, with a file
  path. "No" means no call was found by searching `src/pumpgrok`.
- All provider content is untrusted data, as the desk's constitution
  (clause 7) already requires for feed content.

## 1. What "dependency" means here

Section 2.2 asks for the programs, bridges, oracles, launchpads and
liquidity venues a token depends on, so that one failure shows up as
correlated exposure. For a Solana memecoin the useful layers are:

1. **Token program and mint settings.** SPL Token or Token-2022; who holds
   mint and freeze authority; which Token-2022 extensions are on.
2. **Program code risk.** Which programs the token and its pools run on,
   whether each is upgradeable, who holds the upgrade key, and whether the
   deployed code matches a public, verified build.
3. **Launchpad and liquidity venues.** pump.fun bonding curve, PumpSwap,
   Raydium, Orca, Meteora; pool state and LP lock or burn status.
4. **Oracles.** Pyth and Switchboard, mostly as a dependency of the venues
   and lending protocols around a token, and as a reference price for SOL
   and stablecoins.
5. **Bridges and wrapped assets.** Wormhole, deBridge and others, when a
   quote asset or the token itself is bridged.
6. **Stablecoin issuers.** USDC and USDT on Solana carry issuer freeze
   powers that become a dependency of any USDC- or USDT-quoted pool.
7. **Data providers.** RPC nodes and indexers. They are a dependency of the
   desk itself, not of the token, but an outage there looks the same as
   stale data.
8. **Security and incident signals.** Exploit databases and status pages
   that turn "a dependency failed" into an event.

## 2. What the desk already reads

The desk's data plan today is Solana mainnet JSON-RPC, pump.fun REST,
the PumpPortal websocket and a Jupiter quote (see the `backend` row
definition in [TOOL_CATALOG.md](../TOOL_CATALOG.md), line 20).

| Data | Where in code | Source |
|---|---|---|
| Mint and freeze authority | `src/pumpgrok/tools/onchain/authorities.py` (reads `mintAuthority`, `freezeAuthority`) | Solana RPC |
| Token-2022 extensions (count only, warn on any) | `src/pumpgrok/tools/safety/checks/readers.py` (`check_token2022_extensions`), `src/pumpgrok/risk/entry_checks.py` | Solana RPC |
| Holder concentration | `src/pumpgrok/tools/onchain/holders.py` (`getTokenLargestAccounts`), `top_holders.py`, `market/holders_snapshot.py` | Solana RPC |
| Curve stage (bonding curve or graduated) | `src/pumpgrok/tools/onchain/lp_status.py` (curve account via `getAccountInfo`) | Solana RPC |
| LP lock or burn after graduation | `lp_status.py` returns `lp_mint`, `lp_burned_pct`, `lp_locked_pct`, `locker` as null: "LP-mint lock fields are unwired" | none yet |
| Creator wallet history | `src/pumpgrok/tools/onchain/deployer_history.py` | Solana RPC plus the desk's own reputation book |
| New launches and migrations | `src/pumpgrok/datafeed/portal.py`, `engine/monitor.py`; URL `wss://pumpportal.fun/api/data` in `src/pumpgrok/config/sections/core.py` | PumpPortal |
| Token and trade enrichment | `src/pumpgrok/tools/social/client.py`, `engine/analyzer.py`; `https://frontend-api.pump.fun` | pump.fun REST |
| Route quote (informational) | `src/pumpgrok/tools/market/jupiter.py`, `GET https://api.jup.ag/swap/v2/order`, optional `JUPITER_API_KEY` | Jupiter |
| RPC endpoint list | `src/pumpgrok/config/sections/core.py` and overlays: `https://api.mainnet-beta.solana.com` | Solana public RPC |

The log redaction rules in `src/pumpgrok/logging/redaction.py` already
know Helius and QuickNode URL shapes, but no code calls either today.
`src/pumpgrok/tools/onchain/holders.py` mentions Solscan and gmgn only as
a manual cross-check in a message string.

Gaps against section 2.2: no graduated-pool reader, no LP lock data, no
program upgrade-authority or verified-build check, no oracle, bridge or
stablecoin-issuer data, and no incident feed.

## 3. Token program and extensions

| Source | Dependency exposed | Access | Terms | Freshness | Desk uses? |
|---|---|---|---|---|---|
| Solana RPC `getAccountInfo` on the mint (jsonParsed) | Owning program (SPL Token or Token-2022), mint and freeze authority, supply, decimals, Token-2022 extension list | JSON-RPC, any provider | Depends on the RPC provider (section 9) | As fresh as the read's commitment level | Yes (authorities, extensions count) |
| Solana docs, Token-2022 extension list | Reference for what each extension means | Documentation | n/a | n/a | No |

The extension list on Solana's docs names, among others: TransferFeeConfig,
MintCloseAuthority, DefaultAccountState, NonTransferable, PermanentDelegate,
TransferHook, MetadataPointer, ScaledUiAmount, Pausable and
PermissionedBurn ([extensions](https://solana.com/docs/tokens/extensions.md),
read 2026-12-23). For exposure modelling these matter most:

- **PermanentDelegate.** "A permanent delegate is a mint level authority
  that can authorize transfers and burns for any token account for that
  mint" ([permanent delegate](https://solana.com/docs/tokens/extensions/permanent-delegate.md),
  read 2026-12-23). Holders cannot revoke it.
- **TransferHook.** Each transfer calls another program, so that program
  becomes a dependency (and its upgrade authority with it).
- **Pausable, DefaultAccountState, TransferFeeConfig.** Each gives an
  authority a way to stop, freeze or tax transfers.

The desk today only counts extensions and warns on any. A dependency model
would record which extension, which authority holds it, and for a
transfer hook, which program it calls.

## 4. Program upgrade authority and verified builds

| Source | Dependency exposed | Access | Terms | Freshness | Desk uses? |
|---|---|---|---|---|---|
| Solana RPC on the program's ProgramData account | `upgrade_authority_address`; `None` means immutable | JSON-RPC `getAccountInfo` | RPC provider's terms | Commitment level | No |
| OtterSec verify API, `verify.osec.io` | Whether the deployed program matches a public source build; on-chain and executable hashes | REST: `GET /status/<PROGRAM_ID>`, `GET /verified-programs`, `GET /job/<id>` | Not checked: no terms, auth or rate limit shown on the page | OtterSec "re-verifies all programs every 24 hours" (Solana docs) | No |
| On-chain verify PDA | Repo URL, commit and build arguments the upgrade authority published | Read the PDA owned by `verifycLy8mB96wd9wqq3WDXQwM4oU6r42Th37Db9fC` | Public chain data | Commitment level | No |
| Explorers (Solana Explorer, SolanaFM, Solscan) | Same verification status, for humans | Web UI | Not checked | Not stated | No |

Sources: [program deployment](https://solana.com/docs/core/programs/program-deployment.md)
("Setting the upgrade authority to `None` makes the program immutable"),
[verified builds](https://solana.com/docs/programs/verified-builds) and
[verify.osec.io](https://verify.osec.io/), all read 2026-12-23.

For a pump.fun token the programs worth tracking are the token program,
the pump.fun bonding-curve program, the PumpSwap AMM program
(`pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA`, per
[Helius](https://www.helius.dev/docs/rpc/websocket/stream-pump-amm-data.md),
read 2026-12-23), and any transfer-hook program. A change of upgrade
authority, or a program upgrade, on any of these is a shared-dependency
event across every position on that venue.

## 5. Liquidity venues, pools and LP locks

| Source | Dependency exposed | Access | Terms | Freshness | Desk uses? |
|---|---|---|---|---|---|
| pump.fun bonding curve account | Curve reserves and completion | RPC `getAccountInfo` (desk decodes an ASSUMED layout) | RPC provider's terms | Commitment level | Yes (`lp_status.py`, `market/price.py`) |
| pump.fun frontend REST | Token metadata, trades, holders as pump.fun shows them | REST `frontend-api.pump.fun` | Not checked | Not stated | Yes |
| PumpPortal websocket | New token, migration (graduation) and trade events for pump.fun and PumpSwap | WSS `pumpportal.fun/api/data` | New-token and migration streams free; token and account trade streams need an API key, a linked wallet with at least 0.02 SOL, and cost 0.01 SOL per 10,000 events. Licence is "single, personal, limited" and revocable; resale needs authorisation. One connection only; many connections can bring a one-hour ban | Real-time push | Yes (create and migrate) |
| PumpSwap pool accounts | Graduated pool reserves, LP mint, pool owner | RPC reads on program `pAMM...` | RPC provider's terms | Commitment level | No |
| Raydium API v3, `api-v3.raydium.io` | Pools by token mint, pool info, mint info | REST, no auth mentioned | Not checked: no terms on the overview page | "typically 1–5 minutes stale depending on endpoint" | No |
| Meteora DAMM v2 API, `damm-v2.datapi.meteora.ag` | Pool metadata and "current indexed state" | REST, 10 requests per second | Not checked | Not stated | No |
| Orca Whirlpools | Pool and position state | On-chain reads through Orca's SDKs; no official REST API page found | Not checked | Commitment level | No |
| RugCheck `api.rugcheck.xyz` | Token risk report, LP lockers, insider graph, creator history | REST; public endpoints keyless, lockers and bulk endpoints need a bearer key | Not checked: official terms page not found; endpoint list came from a third-party client's docs | Not stated | No |
| DexScreener API | Pairs per token across venues, liquidity, volume | REST, no key stated | Commercial use allowed but no product that "compete[s] directly"; licence revocable; no making the API "available for third parties"; limits set per plan at checkout | Not stated; profile endpoints state 60 requests per minute; no figure shown for pair endpoints on the page as read | No |

Sources: [PumpPortal data API](https://pumpportal.fun/data-api/real-time)
and [PumpPortal legal](https://pumpportal.fun/legal) (stored copies dated
2026-12-21); [Bitquery on pump.fun graduation](https://docs.bitquery.io/docs/examples/Solana/pump-fun-to-pump-swap)
(a token graduates when the 800 million tradable tokens are sold, then
PumpSwap gets a pool automatically);
[Raydium API v3](https://docs.raydium.io/api-reference/api-v3/overview.md);
[Meteora DAMM v2](https://docs.meteora.ag/developer-guides/damm-v2/api-reference/overview.md);
[RugCheck client docs (third party)](https://zazza123.github.io/cyhole/interactions/rugcheck/interaction.html);
[DexScreener reference](https://docs.dexscreener.com/api/reference) and
[DexScreener API terms](https://docs.dexscreener.com/api/api-terms-and-conditions);
all read 2026-12-23.

LP lock status is the clearest open gap. Pool APIs as read did not expose
lock or burn status. The candidates are (a) reading the LP mint supply and
the largest LP holders over RPC and matching them against known burn
addresses and locker programs, or (b) RugCheck's lockers endpoints, which
need a key and whose terms are unread. Which LP model PumpSwap uses after
graduation (LP burned, held by a program, or neither) was not confirmed
from a primary source in this pass.

## 6. Oracles

| Source | Dependency exposed | Access | Terms | Freshness | Desk uses? |
|---|---|---|---|---|---|
| Pyth Core via Hermes | Signed price updates (pull model) for majors such as SOL and USDC | REST or SSE from Hermes; consumer posts the update on chain | Conflicting on 2026-12-23 (see below) | "~400ms updates" for Core; Hermes "closes each stream after 24 hours" | No |
| Pyth sponsored push feeds on Solana | On-chain price accounts kept fresh by Pyth | RPC read of the feed account | Public chain data | Default 1-minute heartbeat and 0.5% deviation (35 feeds); exceptions at 30 s or 4 min | No |
| Pyth Pro | Push websocket, 1 ms to 1 s channels, Solana listed | WSS with API key | Paid; key and "usage agreement" via the Pyth team; demo tokens expire | Channel-dependent | No |
| Switchboard On-Demand | Pull feeds on Solana; consumer sets `max_stale_slots` and `min_samples` | On-chain read and Rust or TS SDK (crate is MIT) | Service terms not checked | Updated when a consumer pulls; staleness set by the reader | No |

Sources: [Pyth price feeds overview](https://docs.pyth.network/llms-price-feeds.txt),
[Hermes](https://docs.pyth.network/documentation/pythnet-price-feeds/hermes),
[sponsored feeds](https://docs.pyth.network/price-feeds/sponsored-feeds),
[Pyth Pro FAQ](https://docs.pyth.network/price-feeds/pro/faq),
[Solana push feed deprecations, April 30 2026](https://dev-forum.pyth.network/t/deprecation-of-some-pyth-push-feeds-on-solana-april-30th-2026/757),
[switchboard-on-demand crate](https://lib.rs/crates/switchboard-on-demand);
all read 2026-12-23.

Pyth's pages disagreed on the read date. The overview says Core needs "No
API key required — fully permissionless". The Hermes page says Hermes
"takes the same API key" as Pyth Pro and its examples send a bearer key,
and a site banner seen in search results reads "Hermes now requires an API
Key" after the Pyth Core upgrade of August 26, 2026. Treat Hermes access
as unconfirmed until tested.

Pyth also stopped five Solana push feeds on April 30, 2026 (ORCA, HNT,
PENGU, NAV.ONYC, SAMO) with no replacement. A push feed going away is
itself a dependency event for any venue that relied on it.

For memecoins, oracles are mostly an indirect dependency: few pump.fun
tokens have an oracle price. The useful oracle data for a first model is
SOL/USD and the stablecoin prices, plus a list of which venues and lending
protocols around a token read which feed.

## 7. Bridges and wrapped assets

| Source | Dependency exposed | Access | Terms | Freshness | Desk uses? |
|---|---|---|---|---|---|
| Wormholescan API, `api.wormholescan.io/api/v1` | Cross-chain operations, VAAs inside operations, NTT token list and per-manager limits | REST, no key in the example client | Not checked: API terms not shown; site terms linked but not read | Not stated | No |
| deBridge DLN API | Order status and order lists for DLN cross-chain orders | REST; 50 requests per minute without a key, 300 with one, per endpoint | Not checked beyond the limits page | Not stated | No |
| ETHBEAT (formerly L2BEAT) interop pages | Bridge volumes and mechanism (non-minting, lock and mint, burn and mint) for 43 protocols, deBridge DLN among them | Web pages; no API mentioned | Not checked | Last-24h snapshot on the page | No |
| DefiLlama bridges | Bridge volumes per chain | Web dashboard; the API docs page as read did not cover a bridges endpoint | DefiLlama terms (section 10) | Not stated | No |

Sources: [Wormholescan API guide](https://docs.wormhole.com/products/messaging/guides/wormholescan-api/),
[deBridge limits](https://docs.debridge.com/home/resources/status-limits.md),
[ETHBEAT interop summary](https://ethbeat.org/interop/summary) (the old
L2BEAT Wormhole bridge page now redirects there),
[DefiLlama API docs](https://api-docs.defillama.com/llms.txt); all read
2026-12-23.

For a Solana token the practical bridge question is narrow: is the quote
asset or the token itself a wrapped asset, and if so, which bridge minted
it. That is answerable from the mint's authority (a bridge program as mint
authority) and from the bridge's own token list. Per-bridge risk ratings in
the old L2BEAT style were not found on the ETHBEAT page as read.

## 8. Stablecoin issuers on Solana

| Source | Dependency exposed | Access | Terms | Freshness | Desk uses? |
|---|---|---|---|---|---|
| Circle USDC contract addresses | The canonical USDC mint on Solana: `EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v` | Documentation | Not checked | Page stored copy dated 2026-10-28 | No |
| Solana RPC on the USDC and USDT mints | Freeze and mint authority holders (issuer control) | JSON-RPC | RPC provider's terms | Commitment level | No (the same reader as `authorities.py` would do) |
| DefiLlama stablecoins, `stablecoins.llama.fi` | Supply per chain, price, peg history | REST, free host | DefiLlama terms (section 10) | Not stated | No |

Sources: [Circle USDC addresses](https://developers.circle.com/stablecoins/usdc-contract-addresses.md),
[DefiLlama API docs](https://api-docs.defillama.com/llms.txt); read
2026-12-23. Circle's page as read did not describe freeze powers; the
on-chain freeze authority is the primary evidence. Tether's own USDT page
for Solana was not read in this pass.

## 9. RPC, indexers and market data providers

| Source | What it adds | Access | Terms and price as read | Freshness | Desk uses? |
|---|---|---|---|---|---|
| Solana public RPC | Raw chain state | JSON-RPC | Free; 100 requests per 10 s per IP, 40 per method, 40 connections; "not intended for production applications" | Commitment level | Yes (`api.mainnet-beta.solana.com`; the docs page now lists `api.mainnet.solana.com`) |
| Helius | RPC, DAS, Enhanced APIs, LaserStream websocket and gRPC | API key | Free $0, 1M credits, 10 RPC rps, 2 DAS rps; Developer $49; Business $499; Professional $999. gRPC on mainnet from Business. Terms of service not checked | LaserStream websocket "up to 200 ms faster" than standard websocket | No (redaction rule only) |
| QuickNode | RPC, Solana gRPC | API key in URL | Free trial $0 for 1 month, 10M credits, 15 rps; Build $49; Scale $499 includes gRPC (stream limits inconsistent on the page). Terms not checked | Not stated | No (redaction rule only) |
| Triton One | RPC, streaming (Yellowstone family), shred streaming | Pay as you go | $50 prepaid minimum deposit, $10 per million calls plus $0.08 per GB; no free tier listed. Terms not checked | Not stated | No |
| Jupiter Tokens API v2, `api.jup.ag/tokens/v2` | `isVerified`, `organicScore`, `audit` (`mintAuthorityDisabled`, `freezeAuthorityDisabled`, `topHoldersPercentage`), `isSus` flag, liquidity | REST; keyless 0.5 rps; free key 1 rps | Plans: Free $0, Developer $25, Launch $100, Pro $500. The plans page says keyless suits "AI agent or test use cases". Terms of use not checked | Not stated | Partly: the desk uses Jupiter's swap quote, not the Tokens API |
| Birdeye Data API | Prices, OHLCV, token security, holders | API key | Standard $0, 30,000 CUs, 1 rps; Lite $39; Premium $199 with websockets; Business $499 and up. Commercial terms not on the pricing page (stored copy dated 2026-10-27) | Not stated | No |
| DexScreener | See section 5 | REST | See section 5 | Not stated | No |
| Solscan Pro API | Account, token and transfer data | API key | Level 2 $199, Level 3 $399, Level 4 $1,099; no free level on the levels page. Commercial terms not on the page | Not stated | No (mentioned as a manual cross-check) |
| Bitquery | pump.fun and PumpSwap streams, history | API | Prices not on the page read; product pages not read | Product pages say "sub-300ms" in titles; not verified | No |

Sources: [Solana clusters](https://solana.com/docs/references/clusters),
[Helius plans](https://www.helius.dev/docs/billing/plans-and-rate-limits),
[QuickNode pricing](https://www.quicknode.com/pricing.md),
[Triton pricing](https://triton.one/pricing),
[Jupiter Tokens API](https://developers.jup.ag/docs/tokens.md),
[Jupiter plans](https://developers.jup.ag/docs/portal/plans.md),
[Birdeye pricing](https://data.birdeye.so/docs/guides/payment/pricing),
[Solscan levels](https://docs.solscan.io/api-access/solscan-pro-api-levels-and-details);
all read 2026-12-23.

## 10. Aggregated protocol and incident data

| Source | Dependency signal | Access | Terms | Freshness | Desk uses? |
|---|---|---|---|---|---|
| DefiLlama free API (`api.llama.fi`, `stablecoins.llama.fi`) | Protocol TVL, chain TVL, stablecoins | REST, keyless | Pro is $300 a month; free hosts never read a key. Site terms limit use to "personal, non-commercial purposes" and bar automated access and republishing without consent, with liquidated damages up to USD 100,000 per violation. How these site terms apply to the official free API is unclear | Not stated | No |
| DefiLlama hacks | Incident list with date, chains, classification (including "Bridge & Cross-Chain"), technique, amount | Dashboard with CSV export; API endpoint `/api/hacks` is Pro only | As above | Not stated | No |
| SlowMist Hacked | Incident archive filterable by Solana: target, date, loss, attack method, references | Web page; no API or download mentioned | Not checked; page shows "All Rights Reserved" | Newest Solana-filtered entry dated 2026-12-17 on the read date | No |
| OtterSec verify status | A program losing its verified status | REST (section 4) | Not checked | 24-hour re-verification | No |
| Pyth developer forum | Feed deprecations and parameter changes | Forum posts | Not checked | Posted ahead of changes (e.g. April 30, 2026) | No |

Sources: [DefiLlama API docs](https://api-docs.defillama.com/llms.txt),
[DefiLlama terms](https://defillama.com/terms),
[DefiLlama hacks](https://defillama.com/hacks),
[SlowMist Hacked, Solana](https://hacked.slowmist.io/?c=Solana); read
2026-12-23.

An official Solana network status page was not found in this pass; only
third-party status aggregators turned up, which were not used.

## 11. Recommended minimal source set for a first exposure model

The first exposure model (ROADMAP 2.1) needs a dependency graph that is
cheap, reproducible and legal to use. The smallest set that covers the
section 2.2 layers:

1. **Solana RPC (paid provider, not the public endpoint).** Mint owner
   program, mint and freeze authority, full Token-2022 extension list with
   authorities, ProgramData upgrade authority for every program in the
   graph, pool accounts, LP mint supply and largest LP holders, and the
   stablecoin mints' authorities. One source covers layers 1, 2, 3 and 6,
   and its data is public chain state. The public endpoint says it is not
   for production, so this means choosing Helius, QuickNode or Triton
   after reading their terms.
2. **PumpPortal migration stream (already used).** Graduation events tell
   the model when a token's venue dependency moves from the bonding curve
   to PumpSwap.
3. **OtterSec verify API.** Verified-build status for the program set.
   Keyless and small. Terms must be checked first.
4. **Jupiter Tokens API v2.** `isVerified`, `isSus` and `audit` as a
   second opinion on authority and holder checks; the desk already has a
   Jupiter key path.
5. **Pyth sponsored push feeds read over RPC.** SOL/USD and USDC/USD from
   the on-chain accounts, which avoids the Hermes key question.
6. **An incident list kept by hand at first.** DefiLlama hacks CSV and
   SlowMist entries, reviewed by a person and recorded as evidence, until
   a source with clear automated-use terms is found.

Everything else (Raydium, Meteora, Orca APIs, bridges, Birdeye, Solscan,
RugCheck) can wait until positions actually depend on those venues or the
RPC route proves too slow.

## 12. Gaps

- **LP lock or burn status** after graduation has no source with known
  terms. PumpSwap's LP model was not confirmed from a primary source.
- **Transfer-hook programs** are not followed today; a hook adds a program
  dependency that the desk does not see.
- **Program upgrade events** need a watcher (ProgramData changes, upgrade
  authority changes); nothing exposes this as a ready event feed.
- **Bridge risk ratings** in the old L2BEAT style were not found for
  Solana routes on ETHBEAT.
- **Incident feeds with machine-readable access and clear terms** were not
  found. DefiLlama's hack API is paid and its site terms are restrictive;
  SlowMist has no stated API.
- **Freshness is rarely documented.** Only Raydium (1–5 minutes stale),
  Pyth (feed parameters) and OtterSec (24 hours) state it.

## 13. Open questions

1. Does Hermes need an API key after the August 26, 2026 Pyth Core
   upgrade? The pages disagree.
2. Do DefiLlama's site terms ("personal, non-commercial purposes", no
   automated access) apply to its official free API, and does an
   AGPL-3.0 open-source desk count as commercial use?
3. What are RugCheck's API terms, rate limits and key process? Only a
   third-party client's documentation was read.
4. What are the terms of service for OtterSec's verify API, Raydium's API,
   Meteora's API, Wormholescan, Helius, QuickNode, Triton, Jupiter,
   Birdeye and Solscan? Pricing pages were read; terms pages were not.
5. The desk's RPC list uses `api.mainnet-beta.solana.com`, while the
   Solana clusters page now names `api.mainnet.solana.com`. Is the old
   host still served the same way?
6. What happens to PumpSwap LP tokens at graduation, per pump.fun's own
   documentation?
7. PumpPortal's licence is "single, personal, limited". Does that cover a
   desk run by several agents and recorded for replay?
8. Which paid RPC provider's terms allow storing and replaying chain data
   (the desk's replay hashes depend on it)?

## Sources read (2026-12-23)

- https://solana.com/docs/tokens/extensions.md
- https://solana.com/docs/tokens/extensions/permanent-delegate.md
- https://solana.com/docs/core/programs/program-deployment.md
- https://solana.com/docs/programs/verified-builds
- https://solana.com/docs/references/clusters
- https://verify.osec.io/
- https://www.helius.dev/docs/rpc/websocket/stream-pump-amm-data.md
- https://www.helius.dev/docs/billing/plans-and-rate-limits
- https://pumpportal.fun/data-api/real-time
- https://pumpportal.fun/legal
- https://docs.bitquery.io/docs/examples/Solana/pump-fun-to-pump-swap
- https://docs.raydium.io/api-reference/api-v3/overview.md
- https://docs.meteora.ag/developer-guides/damm-v2/api-reference/overview.md
- https://zazza123.github.io/cyhole/interactions/rugcheck/interaction.html
- https://docs.dexscreener.com/api/reference
- https://docs.dexscreener.com/api/api-terms-and-conditions
- https://docs.pyth.network/llms-price-feeds.txt
- https://docs.pyth.network/documentation/pythnet-price-feeds/hermes
- https://docs.pyth.network/price-feeds/sponsored-feeds
- https://docs.pyth.network/price-feeds/pro/faq
- https://dev-forum.pyth.network/t/deprecation-of-some-pyth-push-feeds-on-solana-april-30th-2026/757
- https://lib.rs/crates/switchboard-on-demand
- https://docs.wormhole.com/products/messaging/guides/wormholescan-api/
- https://docs.debridge.com/home/resources/status-limits.md
- https://ethbeat.org/interop/summary
- https://developers.circle.com/stablecoins/usdc-contract-addresses.md
- https://api-docs.defillama.com/llms.txt
- https://defillama.com/terms
- https://defillama.com/hacks
- https://hacked.slowmist.io/?c=Solana
- https://www.quicknode.com/pricing.md
- https://triton.one/pricing
- https://developers.jup.ag/docs/tokens.md
- https://developers.jup.ag/docs/portal/plans.md
- https://data.birdeye.so/docs/guides/payment/pricing
- https://docs.solscan.io/api-access/solscan-pro-api-levels-and-details
