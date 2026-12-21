# Demo video script: PumpDesk in four minutes

Target length 3-4 minutes, screen recording with voiceover. Everything
shown is the paper desk; say so in the first ten seconds and keep a
"PAPER" label on screen throughout. No balances presented as earnings,
no price predictions, no calls to action about any token.

## 0:00-0:20 — The problem

**Visual:** A generic agent chat window typing confidently about a
token.
**Voiceover:** "Agents are great at analysis and terrible at blast
radius. Hand one a wallet and a plausible story and it will act on
both. PumpDesk is a trading desk built so an agent can do the analysis
and still never hold the keys."

## 0:20-0:50 — The desk

**Visual:** SETUP.md seat table; the repository tree (agents/, skills/,
rules/).
**Voiceover:** "Ten seats, each a Markdown job description with hard
permissions. SCOUT hunts. WHALE reads smart money. RUG watches open
positions. RISK can kill anything. Only SNIPER and EXIT can write, and
only against a ticket a human approved by exact ID."

## 0:50-1:40 — A paper cycle

**Visual:** Terminal: `pumpgrok run --mode paper --replay
tests/fixtures/replay/smoke`, then the cycle output and the journal.
**Voiceover:** "This is one full desk cycle on recorded data. Signals
come in, the meme filter admits or rejects, strategies propose intents,
and the ledger records every decision — including the skips. Skips are
most of the output. That is the desk working as intended."
**On screen:** pause on a rejected candidate and its recorded reason.

## 1:40-2:20 — The constitution, enforced

**Visual:** `rules/pumpgrok-team.mdc` scrolling; then
`pumpgrok run --mode live` exiting 3.
**Voiceover:** "The safety rules are not documentation. Live mode is
refused by the binary. The helpers have no signing path at all. A
ticket that RISK killed stays killed — there is no override flag, and
that is deliberate."

## 2:20-3:10 — Many hosts, one desk

**Visual:** The four plugin manifests; docs/hosts/ pages; the
`.agents/` tree regenerating.
**Voiceover:** "The same tree ships for Grok Bot, Claude Code, Cursor
and Grok Build. Muse runs this desk on paper every day. The DotAgents
tree is generated from the same source, so host number six gets exactly
the desk host number one got."

## 3:10-3:40 — Close

**Visual:** Repo front page; CONTRIBUTING.md good-first-issue section.
**Voiceover:** "PumpDesk is AGPL open source. Run it on paper, read
the constitution, fork the seat model for your own agent workflows.
What it will never do is trade your money — and that is the feature."
**End card:** Repo URL, "Research and paper only. Not financial
advice."

## Production notes

- Record at 1080p, terminal font large enough to read on mobile.
- Use fixture data only — never a live wallet, a real key, or a real
  account balance anywhere in frame.
- Captions on; the script above is the caption source.
