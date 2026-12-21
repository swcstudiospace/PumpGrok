# Demo video script: PumpDesk in four minutes

Target length 3-4 minutes, screen recording with voiceover. Everything
shown is the paper desk; say so in the first ten seconds and keep a
"PAPER" label on screen throughout. No balances presented as earnings,
no price predictions, no calls to action about any token.

## 0:00-0:20: The problem

**Visual:** A generic agent chat window typing confidently about a
token.
**Voiceover:** "Agents are great at analysis and terrible at blast
radius. Hand one a wallet and a plausible story and it will act on
both. PumpDesk is a trading desk built so an agent can do the analysis
and still never hold the keys."

## 0:20-0:50: The desk

**Visual:** SETUP.md seat table; the repository tree (agents/, skills/,
rules/).
**Voiceover:** "Ten seats, each a Markdown job description with hard
permissions. SCOUT hunts. WHALE reads smart money. RUG watches open
positions. RISK can kill anything. Only SNIPER and EXIT may request a
trade, and a human sets how far the desk may act on its own."

## 0:50-1:40: A paper cycle

**Visual:** Terminal: `pumpgrok run --mode paper --once --replay
tests/fixtures/replay/smoke`, then the cycle output and the journal.
**Voiceover:** "This is one full desk cycle on recorded data. Signals
come in, the meme filter admits or rejects, strategies propose intents,
and the ledger records every decision, including the skips. Skips are
most of the output. That is the desk working as intended."
**On screen:** pause on a rejected candidate and its recorded reason.

## 1:40-2:20: The constitution, enforced

**Visual:** `rules/pumpgrok-team.mdc` scrolling; then
`pumpgrok run --mode live` exiting 3.
**Voiceover:** "The safety rules are not documentation. In this release
live mode is refused by the code: nine preconditions, and the command
exits 3. The desk process holds no key and has no signing path. A token
that RISK killed stays killed: there is no override flag, and that is
deliberate."

## 2:20-3:10: Many hosts, one desk

**Visual:** The four plugin manifests; docs/hosts/ pages; the
`.agents/` tree regenerating.
**Voiceover:** "The same tree ships for Grok Bot, Claude Code, Cursor
and Grok Build. Muse runs this desk on paper every day. The DotAgents
tree is generated from the same source, so host number six gets exactly
the desk host number one got."

## 3:10-3:40: Close

**Visual:** Repo front page; CONTRIBUTING.md good-first-issue section.
**Voiceover:** "PumpDesk is AGPL open source. Run it on paper, read
the constitution, fork the seat model for your own agent workflows.
What it will not do in this release is trade your money, and that is
the feature."
**End card:** github.com/swcstudiospace/PumpDesk, "Research and paper
only. Not financial advice."

## Production notes

- Record at 1080p, terminal font large enough to read on mobile.
- Use fixture data only: never a live wallet, a real key, or a real
  account balance anywhere in frame.
- Do not show or describe hedging, stablecoin support, high-frequency
  trading or live trading as available; they are roadmap items
  (docs/ROADMAP.md).
- Captions on; the script above is the caption source.
