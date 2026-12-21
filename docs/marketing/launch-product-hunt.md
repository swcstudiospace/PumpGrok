# Launch draft: Product Hunt

## Name

PumpDesk

## Tagline (under 60 characters)

A safety-first trading desk your AI agents run on paper.

## Description

PumpDesk is an open-source (AGPL-3.0) trading desk for AI agents: a
ten-seat Solana memecoin desk packaged as agent instructions (35 skills,
ten specialist seats, and an operator CLI) that runs on the agent host
you already use. It is positioned as an actuarial hedging desk for
memecoins and crypto: every decision is priced against the desk's own
recorded evidence and hard loss limits. Today it limits losses on paper;
the hedging layer is on the public roadmap as Planned, not built.

It exists because agents are being pointed at real-money workflows with
almost no blast-radius discipline. PumpDesk is the opposite shape:

- Private keys, seed phrases and recovery phrases never enter the desk,
  in any mode. The desk process holds no key and has no signing path.
- Only a human can widen what the desk may do: autonomy levels, halts,
  the kill switch clear and any future live start are human-only.
- One seat (RISK) holds an absolute veto, and a kill switch can halt new
  entries and flatten open paper positions.
- Live trading is refused in this release: `pumpgrok run --mode live`
  exits 3 behind a nine-precondition live gate. Research and paper modes
  only.

One tree ships plugin manifests for Grok Bot, Claude Code, Cursor and
Grok Build; Muse drives the same desk in daily paper trading, and a
generated DotAgents adapter covers Dot. A documented strategy pack
explains the desk's strategy format with worked paper-replay examples.

This is research and paper tooling for people building agent systems:
not a signal service, not a bot that trades for you, and not financial
advice. Memecoins are risky even on paper; the point of PumpDesk is
showing how much discipline an agent workflow can carry.

## Topics

Developer Tools, Open Source, Artificial Intelligence, Crypto

## Maker comment (first comment, draft)

Hi, I maintain PumpDesk. It started as my own paper-trading desk and
turned into the thing I wished existed when I started pointing agents
at market data: all of the analysis reach, none of the key custody.
Everything runs on paper; the live path is refused in code, not just
discouraged in docs. Happy to answer questions about the seat model,
the ticket flow, or the host adapters. Issues on the repo
(github.com/swcstudiospace/PumpDesk) are open if you want to argue with
the constitution.

## Gallery checklist

- Screenshot: paper replay output (unedited, labelled paper).
- Screenshot: the ten-seat roster from SETUP.md.
- Diagram: ticket flow (SCOUT lead -> RISK veto point -> human approval ->
  SNIPER) drawn from the desk operating model; keep it factual.
- The demo video (demo-video-script.md) as the lead asset if ready.

## Launch notes

- Launch on a weekday morning Pacific time; maker available in
  comments for the full day.
- Do not solicit upvotes anywhere; link the listing once from the X
  thread and the repo README badge only after the listing is live.
- Do not describe hedging, stablecoin support, high-frequency trading,
  live trading or profit sharing as available; they are roadmap items.
