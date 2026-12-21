# Launch draft: X thread

Draft thread for the PumpDesk rename and host-kit launch. Post from the
project account; each numbered item is one post. No return claims, no
performance figures — per the claims discipline in this folder's README.

---

1/ PumpGrok is now **PumpDesk** — the open-source trading desk for AI
agents. Same repo, same AGPL-3.0 code, same safety constitution. New
name, because the desk was never really about one host.

2/ What it is: a ten-seat Solana memecoin trading desk packaged as agent
instructions. 35 skills, ten specialist seats (SCOUT finds, RISK vetoes,
SNIPER and EXIT are the only writers), and Python helpers that never
sign or send anything.

3/ The constitution is the product: private keys never enter the system.
Only a human-approved ticket may be sent. One seat holds an absolute
veto. Live trading is refused by the code itself — `run --mode live`
exits 3. Research and paper modes only.

4/ One desk, many hosts. Plugin manifests ship for Grok Bot, Claude
Code, Cursor and Grok Build. Muse drives the desk in production paper
trading. A DotAgents adapter is generated from the same tree, and the
host kit in docs/hosts documents the contract for the next host.

5/ New in this release: a documented strategy pack (the format, the
seven registered strategies, two fully worked paper-replay examples), a
community overhaul (contributing guide, code of conduct, issue forms),
and a design spec for read-only Telegram signal sources as SCOUT input —
design only, no scraper.

6/ Why open-source this at all? Agents are being pointed at real-money
workflows right now. The ecosystem needs reference implementations where
an agent gets broad analytical reach and almost no blast radius. That
pattern should be public, forkable and argued with.

7/ Repo: github.com/swcstudiospace/PumpGrok (rename to PumpDesk
incoming; links redirect). Start with SETUP.md, run the paper replay,
read the constitution in rules/. Issues and good-first-issue labels are
open. No promises, no shilling — bring evidence.

---

## Posting notes

- Attach the demo video (see demo-video-script.md) to post 1 if ready;
  otherwise a screenshot of the paper replay output, unedited.
- Do not reply to quote-posts with performance claims about the paper
  desk, even joking ones; link the constitution instead.
- Pin the thread; add the repo link to the account bio at the same time.
