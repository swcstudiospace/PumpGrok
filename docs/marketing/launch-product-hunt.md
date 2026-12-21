# Launch draft: Product Hunt

## Name

PumpDesk

## Tagline (under 60 characters)

A safety-first trading desk your AI agents can run — on paper.

## Description

PumpDesk is an open-source (AGPL-3.0) trading desk for AI agents: a
ten-seat Solana memecoin desk packaged as agent instructions — 35
skills, ten specialist seats, and read-only Python helpers — that runs
on the agent host you already use.

It exists because agents are being pointed at real-money workflows with
almost no blast-radius discipline. PumpDesk is the opposite shape:

- Private keys, seed phrases and recovery phrases never enter the
  system, in any mode.
- The code never signs or sends. The only path to a send is a ticket a
  human approved by exact ID, through a tool the human controls.
- One seat (RISK) holds an absolute veto, and a kill switch flattens
  the process.
- Live trading is refused by the code itself. Research and paper modes
  only.

One tree ships plugin manifests for Grok Bot, Claude Code, Cursor and
Grok Build; Muse drives the same desk in production paper trading, and
a generated DotAgents adapter covers Dot. A documented strategy pack
explains the desk's strategy format with worked paper-replay examples.

This is research and paper tooling for people building agent systems —
not a signal service, not a bot that trades for you, and not financial
advice. Memecoins are risky even on paper; the point of PumpDesk is
showing how much discipline an agent workflow can carry.

## Topics

Developer Tools, Open Source, Artificial Intelligence, Crypto

## Maker comment (first comment, draft)

Hi — I maintain PumpDesk. It started as my own paper-trading desk and
turned into the thing I wished existed when I started pointing agents
at market data: all of the analysis reach, none of the key custody.
Everything runs on paper; the live path is refused in code, not just
discouraged in docs. Happy to answer questions about the seat model,
the ticket flow, or the host adapters — and issues on the repo are
open if you want to argue with the constitution.

## Gallery checklist

- Screenshot: paper replay output (unedited, labelled paper).
- Screenshot: the ten-seat roster from SETUP.md.
- Diagram: ticket flow (SCOUT lead → RISK veto point → human approval →
  SNIPER) drawn from the desk operating model; keep it factual.
- The demo video (demo-video-script.md) as the lead asset if ready.

## Launch notes

- Launch on a weekday morning Pacific time; maker available in
  comments for the full day.
- Do not solicit upvotes anywhere; link the listing once from the X
  thread and the repo README badge only after the listing is live.
