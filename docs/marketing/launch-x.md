# Launch draft: X thread

Draft thread for the PumpDesk rename and host-kit launch. Post from the
project account; each numbered item is one post. No return claims and no
performance figures, per the claims discipline in this folder's README.

---

1/ PumpGrok is now **PumpDesk**: the open-source trading desk for AI
agents, positioned as an actuarial hedging desk for memecoins and crypto.
Same code, same AGPL-3.0 licence, same safety constitution. New name,
because the desk was never really about one host.

2/ What it is today: a ten-seat Solana memecoin trading desk packaged as
agent instructions. 35 skills and ten specialist seats (SCOUT finds, RISK
vetoes, SNIPER and EXIT are the only seats that may request a trade). The
desk process holds no private key and has no signing path.

3/ The constitution is the product: private keys never enter the desk.
One seat holds an absolute veto. Paper first, always. In this release
live trading is refused: `run --mode live` exits 3, and the desk runs in
research and paper modes only.

4/ One desk, many hosts. Plugin manifests ship for Grok Bot, Claude
Code, Cursor and Grok Build. Muse drives the desk in daily paper
trading. A DotAgents adapter is generated from the same tree, and the
host kit in docs/hosts documents the contract for the next host.

5/ Also in the repo: a documented strategy pack (the format, the eight
registered strategies, two fully worked paper-replay examples), a
community overhaul (contributing guide, code of conduct, issue forms),
and a design spec for read-only Telegram signal sources as SCOUT input.
That last one is design only, no scraper.

6/ What is not built yet: the hedging layer itself. Today the desk
limits losses; it does not take offsetting positions. The public roadmap
marks every item Built, Planned, Under review or Exploring, so nobody
mistakes a plan for a feature.

7/ Why open-source this at all? Agents are being pointed at real-money
workflows right now. The ecosystem needs reference implementations where
an agent gets broad analytical reach and almost no blast radius. That
pattern should be public, forkable and argued with.

8/ Repo: github.com/swcstudiospace/PumpDesk (old PumpGrok links
redirect). Start with SETUP.md, run the paper replay, read the
constitution in rules/. Issues and good-first-issue labels are open. No
promises, no shilling. Bring evidence.

---

## Posting notes

- Attach the demo video (see demo-video-script.md) to post 1 if ready;
  otherwise a screenshot of the paper replay output, unedited.
- Do not reply to quote-posts with performance claims about the paper
  desk, even joking ones; link the constitution instead.
- Do not describe the hedging layer, stablecoin support, high-frequency
  trading or live trading as available. Link docs/ROADMAP.md instead.
- Pin the thread; add the repo link to the account bio at the same time.
