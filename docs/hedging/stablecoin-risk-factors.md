# Stablecoin risk factors for PumpDesk 2.0

Status: Proposed design note for issue #266. Nothing here is built yet.

This note answers issue #266: which risks a desk must price when it holds or
trades stablecoins, what data would show each one, and how that data could feed
the planned exposure model and reserving rules. It is a design document only.
It makes no return claims and is not legal advice. Every number in it is a
proposal marked REVIEW, in the style of [docs/RISK_POLICY.md](../RISK_POLICY.md)
section 2.

Web sources were read on 2026-12-23 (Sydney time) and are listed in section 9,
cited as [S1], [S2] and so on. Some pages were served from a cached copy, so a
fact can be a few days older than its read date. Like every feed in the plan,
they are untrusted data (constitution clause 7), read as evidence only.

## 1. Where this fits in the plan

- [docs/ROADMAP.md](../ROADMAP.md) section 4, "Stablecoins (Exploring)", gives
  stablecoins two roles: assets with their own risks (the peg, the issuer and
  its reserves, the chains and bridges they move on), and the reserve that the
  hedging layer holds. The desk does not trade, price or hold them today, and
  the 2.0 plan has no phase for them yet.
- ROADMAP 2.1 (exposure model) wants per-position and book exposure, loss
  distributions and tail measures, each with its data window. ROADMAP 2.2 wants
  a dependency graph; stablecoins add issuers, banks, custodians, bridges and
  redemption channels to it. ROADMAP 2.5 wants a capital policy written like a
  reserving memo.
- [.planning/pumpdesk-2.0/REQUIREMENTS.md](../../.planning/pumpdesk-2.0/REQUIREMENTS.md)
  P2-HEDGE-01 to P2-HEDGE-04 ask for an exposure report, a sourced dependency
  graph, tail measures with window and sample size, and feeds with a fail-closed
  parser and a freshness metric where stale input yields BLIND.
- [.planning/pumpdesk-2.0/RISKS.md](../../.planning/pumpdesk-2.0/RISKS.md) RK-10
  and Q6 cover paid data licences, which several feeds below may need. The
  [2.0 README](../../.planning/pumpdesk-2.0/README.md) lists the hedging layer
  as feeds plus hedge candidates in paper. This note adds no phase.

The central idea: **a stablecoin balance is a position, not cash.** The
exposure model should carry it with a mark, a haircut and dependencies, like a
memecoin position with different risk factors.

## 2. Three classes of stablecoin

| Class | Examples on Solana | What backs the peg | Main failure mode |
|---|---|---|---|
| Fiat-reserved, custodial | USDC (Circle), USDT (Tether), PYUSD (Paxos) | Cash and short government debt held for the issuer | Reserve loss or lock-up, issuer action, redemption friction |
| Bridged or wrapped copy of the above | Bridge-minted copies of a token from another chain | Tokens locked in a bridge on another chain | Bridge exploit or halt; the issuer does not stand behind the copy |
| Synthetic or algorithmic | USDe (Ethena, a hedged "synthetic dollar"); UST (Terra, failed 2022) | A hedged derivatives book, or a mint/burn link to a volatile token | Reflexive run, funding losses, venue and custodian failure |

Circle says USDC on Solana is native, uses the SPL standard, and that bridged
versions are not issued by Circle [S5]. Its bridged USDC terms say "Bridged USDC
is not USDC": Circle does not redeem it directly, it is not backed by Circle's
reserves, and Circle cannot freeze it if stolen [S3]. So the desk must treat each
mint as its own asset, even when two mints share a ticker.

## 3. Risk factors

### 3.1 Depeg (market price away from par)

**What can go wrong.** The token trades below (rarely above) one unit of its
reference currency. The desk's mark falls, exits cost more, and any hedge sized
in that stablecoin is off by the same amount.

**How fast.** Minutes to days. USDC fell "below 90 cents" on 11 March 2023 after
Circle disclosed USD 3.3 billion of reserves, about 8 % of the total, at the
failed Silicon Valley Bank; it was near parity again by midnight on 12 March
[S6, S7]. UST first lost its peg on 7 May 2022, again on 9 May, and was near
USD 0.15 by 13 May [S25]. USDe fell to USD 0.65 on one exchange's spot book on
10 October 2025 and recovered there within about 40 minutes, while it stayed
near par on decentralised venues [S26].

**Data.** DEX pool reserves and prices on Solana (fresh every slot); CEX order
books (best bid, depth within 10 and 50 bps of par, spread) per venue; oracle
prices and confidence bands; and cross-venue divergence. The USDe case shows a
depeg can be local to one venue's book and margin engine [S26]; the UST case
shows a pool imbalance leading a wider run [S25].

**Metrics and thresholds (REVIEW).**
- `peg_dev_bps`: volume-weighted price across at least two independent venues,
  minus par. Watch at 25 bps, alert at 50, critical at 100 sustained for
  5 minutes on two or more venues. Synthetic coins: double the watch band, same
  critical level.
- `venue_divergence_bps`: largest gap between two venues. Above 100 bps the desk
  marks at the worst venue it could actually exit on.
- `pool_skew`: share of the stablecoin in a two-asset stable pool. Alert above
  0.70, critical above 0.85 (the pool drain before UST's run [S25]).

**Exposure and reserving.** Mark every stablecoin position at the conservative
exit price, never at par. A critical depeg stops new exposure to that coin (as
BLIND does in RISK_POLICY 2.4) and cuts its reserve value to its mark minus its
haircut (section 5).

### 3.2 Reserve quality and transparency

**What can go wrong.** Reserve assets lose value, turn illiquid, or are stuck at
a failed bank or custodian. The coin can trade below par even if fully backed on
paper, because holders cannot reach the reserves quickly.

**How fast.** The loss can come in a day (a bank failure); the disclosure can lag
by weeks, and that lag is itself a risk.

**What issuers publish.**
- Circle: weekly reserve disclosure; most reserves in the Circle Reserve Fund, a
  registered government money market fund, the rest bank cash; monthly
  third-party assurance from a Big Four firm. The latest linked monthly
  attestation on the read date was October 2026 [S1].
- Tether: daily circulation figures and quarterly reserve reports with an
  independent auditor report as of each quarter-end. Its document says
  composition "is subject to change at Tether's sole discretion" and reserve
  reports "are not financial statements" [S9]. The transparency page itself
  named no auditor and no report date [S10].
- Paxos (PYUSD): monthly reserve reports, by KPMG LLP from February 2025; latest
  linked month November 2026; issuer regulated by the New York State Department
  of Financial Services [S11].

**Regulation that sets a floor (not legal advice).**
- United States: the GENIUS Act was enacted on 18 July 2025 and takes effect on
  the earlier of 18 months after enactment or 120 days after final regulations
  [S20]. The Senate-passed text requires reserves on "an at least 1 to 1 basis"
  in listed assets such as cash and Treasury bills of 93 days or less, monthly
  publication of reserve composition, a monthly report examined by a registered
  public accounting firm, and a CEO and CFO certification (section 4(a)) [S18].
  A secondary source reports that the OCC finalised its rule in October 2026 and
  gives the effective date as 18 January 2027 [S21].
- European Union (MiCA): issuers of asset-referenced tokens keep a legally
  segregated reserve, independently audited every six months (Article 36)
  [S23], and their holders may redeem "at all times" (Article 39) [S24].
  E-money token holders may redeem "at any time and at par value", and
  redemption "shall not be subject to a fee" (Article 49) [S22].

Legal review is needed before the desk relies on any of these for a particular
issuer or holder: whether a coin is in scope, and what a non-US, non-EU holder
can claim, are legal questions.

**Data.** Reserve composition by asset type, maturity and custodian; bank
concentration; report as-of date; attested reserves against on-chain supply on
that date.

**Metrics and thresholds (REVIEW).**
- `attestation_lag_days`: days since the report's as-of date. Monthly reporters:
  alert above 45, critical above 75. Quarterly reporters start one haircut tier
  lower instead (section 5).
- `reserve_cover`: attested reserves over supply at the as-of date. Below 1.00
  is critical.
- `cash_bank_concentration`: largest single bank's share of reserves, where
  disclosed. Alert above 25 % (an 8 % share moved USDC's price [S6]).
- `non_hqla_share`: reserves outside cash and short government debt. Above 10 %
  lowers the coin one haircut tier.

**Exposure and reserving.** Reserve quality sets the issuer's haircut tier. The
issuer, its main banks and its fund manager become dependency nodes (ROADMAP
2.2), so one bank failure shows as correlated exposure across every coin banked
there.

### 3.3 Issuer freeze, blacklist and seizure powers

**What can go wrong.** The issuer, or whoever holds a token authority, stops a
holder's tokens from moving, or moves or burns them. On Solana these powers sit
on the mint:

- Freeze authority: freezes any token account, "rendering the account unusable
  until thawed" [S16]. Default account state: new accounts start frozen until
  thawed [S16, S17].
- Permanent delegate (Token-2022): "can transfer or burn tokens from every token
  account for the mint"; holders cannot revoke it [S15].
- Pausable (Token-2022): halts all mint, burn and transfer activity [S17].
- Transfer hook and transfer fee: a program can reject transfers, and a fee can
  mean not every token arrives [S16, S17].

PayPal's developer blog says PYUSD on Solana uses the permanent delegate "for
regulatory purposes, as it allows for seizing funds as required by law
enforcement", with a transfer hook and transfer fee initialised but inactive
[S12]. Circle's terms let it block addresses, freeze USDC "temporarily or
permanently", and say a blocked holder "may forfeit" the right to redeem [S2].
Tether "may freeze, burn, or block the transfer" of its tokens [S9]. The GENIUS
Act requires a US issuer to be able to "seize, freeze, burn, or prevent the
transfer" of its coins under a lawful order [S18, S19].

**How fast.** One transaction, with no market warning. For an honest desk the
real risk is indirect: a freeze of a pool, vault or counterparty on its exit
path, or a pause of the whole mint, can trap its balance.

**Data.** The mint's authorities and Token-2022 extension list, read live per
ticket (clause 6 already requires this for memecoins); freeze, thaw, pause and
delegate-transfer instructions from the authority keys' transaction history;
the frozen flag on the desk's own token accounts and on pool vaults it trades
through; issuer blocklists where published, and sanctions lists.

**Metrics and thresholds (REVIEW).**
- `control_surface`: a score from freeze, permanent delegate, pausable, an
  active transfer hook and a non-zero fee. It adds to the haircut; it is not a
  ban, since every regulated fiat-reserved coin has some of these powers.
- `authority_changed`: any change to an authority or extension since the last
  read is critical; the coin is BLIND until a human reviews it.
- `frozen_dependency` (a desk account or exit-path pool vault frozen) and
  `mint_paused`: critical at once.

**Exposure and reserving.** A frozen desk account is written down to zero in the
reserve until thawed, with a halt only a human clears. Pools with frozen vaults
leave the exit path, which changes the liquidity input to the tail measures.

### 3.4 Redemption access (who, how much, how fast, on which chain)

**What can go wrong.** "Redeemable 1:1" holds only for some holders, in some
sizes, through some channels. A small desk usually exits through the market, so
in a stress event it may sell at a discount while large, onboarded holders
redeem at par.

**What the issuers say.**
- Circle: only Circle Mint account holders redeem with Circle, after KYC, in
  supported jurisdictions, at par "less fees where applicable"; Circle may delay
  redemptions it suspects [S2]. Under its MiCA policy, retail EEA holders are
  paid generally within 5 business days after verification, and stress events
  can defer this [S4].
- Tether: only KYC-verified customers redeem directly; minimum USD 100,000; fee
  the greater of USD 1,000 or 0.1 %; a USD 150 verification fee; redemptions may
  be delayed or suspended in listed cases [S8, S9].
- PYUSD: Paxos documents transfers and redemption for onboarded Paxos users and
  partners; the page shows Ethereum only, not Solana [S13].
- Bridged copies: only unbridged to the native token on the origin chain, and
  only while bridge and network work [S3].
- Ethena USDe: minting and redeeming need an address whitelisted after KYC/AML
  checks, and US users cannot use the application [S29].

**Chain-specific redemption.** From Solana, the path may run through the
issuer's account system, a cross-chain transfer, or a bridge. Each hop adds
time, fees and a dependency, so the desk records the path per mint rather than
assuming headline terms apply on Solana.

**Data.** Issuer terms pages (hashed when read); net mint and burn of Solana
supply per hour; DEX price against par during heavy burns.

**Metrics and thresholds (REVIEW).**
- `desk_can_redeem`: per mint, set by a human, default false. While false, the
  desk's exit price is the market price only.
- `net_burn_24h_pct`: net burn as a share of Solana supply over 24 hours. Alert
  above 5 %, critical above 10 % (a run signal).
- `redemption_terms_changed`: a changed page hash raises an alert for review.

**Exposure and reserving.** The liquidity horizon in the tail model is the
market exit time unless `desk_can_redeem` is true. Fees and minimums enter the
cost of exit.

### 3.5 Chain, bridge and form risk

**What can go wrong.** A bridged copy loses its backing when the bridge is
exploited. In February 2022 an attacker minted 120,000 wETH on Solana with no
ETH behind it through a signature-verification flaw in the Wormhole bridge; the
bridge's parent replaced the ETH the next day [S30]. A rescue is not something
to price in. A chain halt or congestion can block exits for every stablecoin on
that chain at once.

**Data.** Native against bridged supply per ticker on Solana; bridge locked
balances on the origin chain against minted supply on Solana; bridge pause and
incident feeds; Solana slot and confirmation health.

**Metrics and thresholds (REVIEW).** `bridge_cover` (origin locked balance over
Solana minted supply): critical below 0.99. `form` (native, issuer cross-chain,
third-party bridge): third-party bridged forms take a lower tier and are not
reserve-eligible by default.

**Exposure and reserving.** Each bridge is a dependency node. A bridge incident
marks every position bridged through it BLIND and applies the bridged haircut.

### 3.6 Regulatory and issuance halts

**What can go wrong.** A regulator stops an issuer from minting. The New York
regulator ordered Paxos to stop minting Paxos-issued BUSD, while 1:1 redemption
continued for customers in good standing [S14]. Such a halt shrinks liquidity
slowly rather than breaking the peg, but it can strand market makers and pools.

**Data.** Regulator notices, issuer announcements, and a mint rate at zero while
burns continue. **Metric (REVIEW):** `issuance_halted` (no mint for 7 days while
burns continue, or an official notice) raises an alert and stops new reserve
allocation to that coin.

**Legal review needed** on which regimes apply to the desk itself as a holder,
especially if stablecoins ever touch the follow or profit-share programme
(ROADMAP 3.1, under review).

### 3.7 Synthetic and algorithmic stablecoins (a separate class)

These hold their peg through market mechanisms, not cash and bills, and must
never be priced with the fiat-reserved model.

- **Reflexive (algorithmic) design.** UST was redeemable against newly minted
  LUNA. Selling UST minted LUNA, which crushed LUNA and further weakened UST;
  prices went from about USD 1 and USD 87 on 5 May 2022 to about USD 0.2 and
  almost nothing by 13 May [S25]. A coin backed by its own sister token is a
  volatile asset with a soft target price.
- **Hedged synthetic design (USDe).** Ethena lists funding, liquidation,
  custodial, exchange failure, backing asset, stablecoin and margin collateral
  risks [S27], and says negative funding periods are expected, with a reserve
  fund to step in when revenue falls short [S28].
- **Venue-specific depegs.** The October 2025 USDe event was deepest on one
  exchange whose margin engine marked collateral at its own spot price [S26]. A
  synthetic coin used as collateral where the desk trades is a liquidation risk,
  not only a price risk.

**Data.** Funding rates on the hedge venues; published backing and reserve-fund
size; open-interest share; custodian and exchange concentration; staking
wrappers and unlock queues; cross-venue divergence (3.1).

**Metrics and thresholds (REVIEW).**
- `funding_drag_7d`: annualised negative funding over 7 days on hedge venues.
  Alert on any sustained negative value; critical when 30-day drag exceeds the
  published reserve fund.
- `backing_ratio`: published backing over supply; critical below 1.00.
- `custodian_concentration`: largest custodian or exchange share of backing;
  alert above 40 %.

**Exposure and reserving.** Synthetic coins take the lowest reserve tier and are
not reserve-eligible by default; coins backed by their own sister token get no
stablecoin treatment at all.

## 4. Risk, data, freshness and source

| Risk | Data | Freshness | Source |
|---|---|---|---|
| Depeg | DEX pool reserves and price | Per slot | Solana RPC |
| Depeg | CEX order book depth and spread | Seconds | Exchange APIs (licence per RK-10) |
| Depeg | Oracle price and confidence | Seconds | On-chain oracle accounts |
| Reserve quality | Composition, custodians | Weekly to quarterly, plus report lag | Issuer pages [S1, S10, S11] |
| Reserve quality | Attestation or audit date and cover | Monthly or quarterly, weeks late | Issuer reports [S1, S9, S11] |
| Freeze and seizure | Mint authorities and extensions | Per slot | Mint account via RPC |
| Freeze and seizure | Freeze, thaw, pause, delegate transfers | Per slot | Authority transaction history via RPC |
| Freeze and seizure | Frozen flag on desk and pool vault accounts | Per slot | Token accounts via RPC |
| Redemption | Terms, minimums, fees, timing | When changed (poll daily, hash) | Issuer terms [S2, S4, S8, S9] |
| Redemption | Net mint and burn on Solana | Per slot, summed hourly | Supply deltas via RPC |
| Chain and bridge | Native against bridged supply | Per slot | Mint supplies via RPC |
| Chain and bridge | Bridge locked balance | Per block on origin chain | Origin-chain RPC |
| Chain and bridge | Bridge and chain incidents | Minutes to hours | Incident and news feeds (ROADMAP 2.3) |
| Regulatory halt | Regulator and issuer notices | Hours to days | Regulator sites [S14, S20], issuer news |
| Synthetic | Funding rates, open interest | Minutes | Derivatives venue APIs |
| Synthetic | Backing, reserve fund, custodians | Daily to weekly | Protocol pages [S27] |

Freshness budget (REVIEW): on-chain reads older than 60 seconds and order books
older than 30 seconds are stale, and a stale required input yields BLIND, as
P2-HEDGE-04 demands. Reports and terms pages are slow by nature, so their
staleness feeds the haircut (3.2) instead of BLIND. Every reading carries a UTC
timestamp and source (clause 6); issuer pages are hashed when read; a page that
says "fully backed" is a claim to check against its report and on-chain supply.

## 5. How this feeds the exposure model and reserving

**Exposure model (ROADMAP 2.1).**
- Each stablecoin balance is a position keyed by mint, not ticker, with issuer,
  form, bridge and redemption path as dependency attributes (P2-HEDGE-01, 02).
- Book exposure adds views by issuer, by bank or custodian and by bridge, so one
  failure shows as one correlated loss.
- Tail measures run named historical stress scenarios, each with its source: a
  10 % one-day drop with recovery in 2 days (USDC 2023 [S6, S7]); a 35 %
  venue-local drop for 1 hour (USDe 2025 [S26]); a slide to 0.15 over 8 days
  (UST 2022 [S25]); a freeze of one desk account with no recovery; and a 100 %
  loss of a bridged form (Wormhole 2022 [S30]). These are scenarios, not
  forecasts. The desk has no history of its own here, and every estimate must
  say so.

**Reserving (ROADMAP 2.5).** A proposed haircut ladder, all REVIEW, to be
calibrated in paper and never claimed as accurate:

| Tier | Description | Haircut on reserve value |
|---|---|---|
| A | Native, fiat-reserved, monthly examined report, lag within limits | 2 % |
| B | Native, fiat-reserved, quarterly reporting or a lag alert | 5 % |
| C | Issuer cross-chain or third-party bridged copy of tier A or B | Base tier plus 10 % |
| D | Hedged synthetic | 25 % |
| E | Algorithmic, backed by its own sister token | Not reserve-eligible; priced as a volatile token |

Add-ons: `control_surface` up to 3 %; a depeg alert doubles the haircut; a
critical signal on any factor sets the coin's reserve value to its exit mark
minus the tier haircut and stops new allocation.

Proposed reserve rules (REVIEW):
- At most 50 % of the reserve in one issuer, and at least two issuers whenever
  stablecoins are used in the reserve at all.
- Tiers C, D and E do not count toward the reserve by default.
- The reserve is sized from the 2.1 tail measures net of haircuts, so a
  stablecoin failure cannot leave it short when it is needed.
- Haircuts and limits live in version-controlled config owned by RISK; a change
  restarts the paper window as RISK_POLICY section 7 does today.

## 6. Where legal review is needed

This note gives no legal advice. Before any build, counsel should say: which
stablecoin rules (GENIUS Act, MiCA, others) bear on the desk or its users as
holders; whether any redemption right is open to them in their jurisdictions;
what the desk must do if an account of its own is frozen under a lawful order;
and how holding stablecoins interacts with the profit-share design under review
(ROADMAP 3.1, RISKS.md section 3).

## 7. Open questions

1. Which coins come first: native USDC only, or USDC, USDT and PYUSD together?
   This sets which issuer feeds to build.
2. Should the reserve hold stablecoins at all, or SOL only, until the model has
   paper history?
3. The constitution funds the throwaway wallet with USDC
   (`rules/pumpgrok-team.mdc:28`, quoted in RISK_POLICY section 1), while
   ROADMAP section 4 says the desk does not hold stablecoins and paper equity is
   in SOL (RISK_POLICY 2.2). Should the wording be reconciled, and should the
   freeze checks in 3.3 apply to that wallet's USDC today?
4. Which CEX and oracle data sources are allowed under licence (RK-10, Q6)?
5. Should `desk_can_redeem` ever be true? That means the owner holds an issuer
   account, a business and legal decision.
6. Are the thresholds and haircuts in sections 3 to 5 the right starting points
   for paper calibration, or should they start stricter?
7. Which seat owns stablecoin feeds and haircuts: RISK alone, or RISK with a new
   data seat in `ownership.yaml`?

## 8. Not verified from a primary source

Whether the native USDC and USDT mints on Solana have a freeze authority set
(read it live per 3.3, never assume it); the GENIUS Act section numbers as
enacted (read from the Senate-passed text [S18]); the OCC final rule (secondary
report [S21]); and the exact USDC low in March 2023 (news report [S7]).

## 9. Sources

All read on 2026-12-23 (Sydney time); some were served from a cache.

- [S1] Circle, USDC transparency: https://circle.com/en/transparency
- [S2] Circle, USDC Terms (updated 15 October 2026): https://www.circle.com/legal/usdc-terms
- [S3] Circle, Bridged USDC Terms (updated 15 October 2026): https://www.circle.com/en/legal/bridged-usdc-terms
- [S4] Circle, MiCA Redemption Policy (updated 15 September 2026): https://www.circle.com/legal/mica-redemption-policy
- [S5] Circle, USDC on Solana: https://www.circle.com/multi-chain-usdc/solana
- [S6] Circle press release, 13 March 2023: https://www.circle.com/pressroom/3-3-billion-of-usdc-reserve-risk-removed-dollar-de-peg-closes
- [S7] Fortune, 12 March 2023 (secondary, price low): https://fortune.com/crypto/2023/03/12/circle-adds-cross-river-as-banking-partner-and-expands-bny-ties-usdc-peg-closes
- [S8] Tether, Fees: https://tether.to/en/fees/
- [S9] Tether, Relevant Information Document, 20 February 2026: https://tether.to/public/Relevant_Information_Document_-_Tether_International,_S.A._de_C.V..pdf
- [S10] Tether, Transparency: https://tether.to/ru/transparency/?tab=reports
- [S11] Paxos, PYUSD transparency: https://www.paxos.com/pyusd-transparency
- [S12] PayPal Developer blog, PYUSD and Solana Token Extensions, 16 June 2025: https://developer.paypal.com/community/blog/pyusd-solana-token-extensions
- [S13] Paxos docs, PYUSD transfers and redemptions: https://docs.paxos.com/stablecoin/pyusd/pyusd-transfers-redemptions
- [S14] NYDFS, Notice Regarding Paxos-Issued BUSD: https://www.dfs.ny.gov/consumers/alerts/Paxos_and_Binance
- [S15] Solana docs, Permanent Delegate: https://solana.com/docs/tokens/extensions/permanent-delegate
- [S16] Solana docs, Add Solana to Your Exchange: https://solana.com/developers/docs/defi/exchange
- [S17] Solana docs, Token Transfer Controls for Regulated Issuers: https://solana.com/developers/docs/tokenization/design/choosing-controls
- [S18] GENIUS Act, S. 1582 as passed by the Senate: https://www.congress.gov/119/bills/s1582/BILLS-119s1582es.htm
- [S19] White House fact sheet on the GENIUS Act, July 2025: https://www.whitehouse.gov/fact-sheets/2025/07/fact-sheet-president-donald-j-trump-signs-genius-act-into-law/
- [S20] OCC Bulletin 2026-3, 25 February 2026: https://occ.gov/news-issuances/bulletins/2026/bulletin-2026-3.html
- [S21] Decrypt, 21 October 2026 (secondary, OCC final rule): https://decrypt.co/381502/occ-finalizes-genius-act-stablecoin-rules-ahead-of-january-deadline
- [S22] MiCA Article 49 (ESMA rulebook): https://www.esma.europa.eu/publications-and-data/interactive-single-rulebook/mica/article-49-issuance-and-redeemability-e
- [S23] MiCA Article 36 (ESMA rulebook): https://www.esma.europa.eu/publications-and-data/interactive-single-rulebook/mica/article-36-obligation-have-reserve-assets
- [S24] MiCA Article 39, redemption of asset-referenced tokens (ESMA rulebook): https://www.esma.europa.eu/publications-and-data/interactive-single-rulebook/mica/article-39-right-redemption
- [S25] Briola et al., "Anatomy of a Stablecoin's failure: the Terra-Luna case", arXiv:2207.13914: https://arxiv.org/pdf/2207.13914.pdf
- [S26] 21Shares, on the October 2025 USDe depeg (a pro-DeFi viewpoint): https://www.21shares.com/fr/insights/why-did-ethenas-stablecoin-remain-stable-onchain-but-depegged-on-binance
- [S27] Ethena docs, Risks: https://docs.ethena.fi/solution-overview/risks
- [S28] Ethena docs, Funding Risk: https://docs.ethena.fi/solution-overview/risks/funding-risk
- [S29] Ethena docs, FAQ: https://docs.ethena.fi/resources/faq
- [S30] CertiK, Wormhole bridge exploit analysis: https://www.certik.com/blog/wormhole-bridge-exploit-incident-analysis
