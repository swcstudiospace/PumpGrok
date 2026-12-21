# PumpDesk 2.0: target architecture

Proposed. Every box below is a plan; RESEARCH.md holds the facts it rests on.

## 1. Shape

```
                 +---------------------------------------------------------+
  Muse (tools) ->|  Agent API (OpenAPI, versioned)   Phoenix endpoints     |
  Dots (chat)  ->|  Discord surface (read-only, allowlisted)  LiveView UI  |
                 +---------------------------+-----------------------------+
                                             |
                 +---------------------------v-----------------------------+
                 |  Elixir/OTP host (Phoenix app)                          |
                 |   - supervision tree: ten seats, feeds, recorder        |
                 |   - event bus (P0 lane for kills and halts)             |
                 |   - LLM seat gateway (Grok) - may stay a Python service  |
                 |   - health, metrics, doctor                             |
                 +------+-------------------+---------------------+--------+
                        | Port (default)    | NIF (opt-in)        | client
                        v                   v                     v
            +-------------------+  +------------------+   +------------------+
            | Rattle core exe   |  | Rustler crate -> |   | Temporal Rust    |
            | (proved = True)   |  | Rattle .so       |   | workers          |
            | curve, fees, risk |  | (proved = False) |   | record, backtest,|
            | checks, ledger    |  | same functions   |   | promote, arm     |
            | fold              |  |                  |   | expiry, settle   |
            +-------------------+  +------------------+   +------------------+
                        |
                        v  intents only (never keys)
            +-----------------------------------------------+
            | desk-signer (separate uid, one key, clause 1) |
            | live off by default; arm records (clause 2)   |
            +-----------------------------------------------+
                        |
                        v
            user's RPC endpoint (optional HFT module: user-deployed, co-located)
```

## 2. Components

### 2.1 Trading core (Rattle)

Scope, smallest first:

1. Bonding-curve fill math in integer base units (today
   `src/pumpgrok/execution/paper_adapter/adapter.py` and
   `src/pumpgrok/tools/onchain/curve_layout.py` decoding).
2. Fee model v2.
3. RiskBudget and the RiskEngine checks that are pure functions of state
   (`src/pumpgrok/core/risk_budget.py`, `src/pumpgrok/risk/engine/core.py`).
4. The ledger reducer fold, and the hash chain if the Rattle standard library
   can provide or be given a verified SHA-256 (else the host computes it).
5. Strategy signal evaluation for the baseline strategies.

Out of scope for the core: networking, TLS, JSON, LLM calls, file layout of the
ledger, scheduling. Rattle lacks TLS and JSON (RESEARCH R1.8), so the core
speaks a fixed binary frame format (length-prefixed, little-endian integers,
no floats) that the host encodes and decodes.

Contracts to prove, at minimum: no overflow in lamport arithmetic; fills never
exceed curve reserves; a risk check refuses whenever any configured limit is
crossed; the reducer is a pure function of its input rows; integer division
rounds in the desk's documented direction.

The Python core stays in the tree as the reference oracle until the owner
retires it. Every Rattle function has a differential test against its Python
twin (REQUIREMENTS P2-CORE-02).

### 2.2 The NIF versus Port decision

The owner asked to bind the Rattle core to Phoenix with NIFs through the Rust
SDK. That works (RESEARCH R1.5, R1.6, R4.2) and this plan keeps it, with two
facts that change where it belongs:

- A Rattle library called by foreign code must be built `proved = False`
  (R1.7). The bytes-level guarantee that motivates Rattle does not cover the
  NIF build.
- A panic in Rattle, or any memory fault in the NIF path, ends the BEAM node:
  every seat, the bus and the web endpoint at once (R1.6, R4.1).

So 2.0 builds both bindings over one Rattle crate and one frame format:

| | Port (default) | NIF (opt-in, fast path) |
|---|---|---|
| Process | separate OS process, one per core instance | inside the BEAM node |
| Proof | executable-level verdict kept (`proved = True`) | contracts on functions only; executable unproved |
| Crash | supervisor gets an exit and restarts the core; seats keep running | node dies; whole desk restarts |
| Cost per call | a pipe round trip [measured in Phase 4] | a function call; dirty scheduler for any call that can exceed about 1 ms |
| Used for | paper desk, risk checks, everything by default | the HFT module's inner loop, only if Phase 4 measures that the Port round trip breaks the HFT budget |

The choice is a config switch with a parity test: the same replay through
either binding must yield the same ledger hash.

### 2.3 Elixir/OTP host and Phoenix

- One OTP application per concern (seats, feeds, bus, recorder, api), under a
  supervision tree that restarts a failed seat without touching the others. This
  replaces the asyncio supervisor's bounded restarts and latches; the latching
  semantics (halts that only a human clears, BLIND treated as KILL) move over
  unchanged and keep their tests.
- Phoenix serves health, metrics, the agent API and a LiveView dashboard.
  Phoenix PubSub can fan reports out to the Discord surface and the dashboard.
- The Clock rule carries over: no direct wall-clock reads in decision code; a
  replay clock drives the host in tests (ADR 0002).
- LLM seats: the Grok gateway and seat prompts can stay a Python service behind
  a Port or HTTP at first, so the ten-seat behaviour does not change while the
  platform does (open question Q8).

### 2.4 Durable workflows (Temporal Rust SDK)

Workflows for work that must survive restarts and that is not on the trading
hot path:

- dataset recording and sealing (today `run --record`);
- backtest runs, evidence grading and the BACKTEST to PAPER to LIVE_ELIGIBLE
  promotion lifecycle;
- arm record lifecycle: creation by a human, the 168-hour expiry, revocation;
- daily and weekly reports;
- later, if ever approved: profit-share settlement windows (RISKS.md section 3).

Workers are Rust. The Elixir host starts and signals workflows through a small
Rust client (no official Elixir SDK, RESEARCH R2.3). Workflow code follows the
Clock and seeded-RNG rules, because the SDK's nondeterminism check misses wall
clock and random calls (R2.2).

### 2.5 Bot access: Muse, Dots and Discord

- One agent API, contract first (OpenAPI before code, ADR 0003), versioned,
  with per-caller tokens and least-privilege scopes like today's desk gateway.
- Muse uses it as tools. Dots, which cannot run tool calls the way Muse does,
  uses a chat-command surface that maps one command to one API call.
- Scopes: read (state, reports, health), paper (paper tickets within the
  autonomy level a human set). No scope can arm live trading, change limits or
  move funds. A live send stays a human act under clause 2.
- Discord: the desk may only post through `notify.alert` to allowlisted
  channels (RISK_POLICY 4.1). Under today's policy that means operator reports
  to allowlisted operator channels, and nothing that promotes or signals a
  token. A community bot that posts trade signals or onboards followers needs
  the policy change in RISKS.md section 3 first.

### 2.6 Actuarial hedging layer

Implements docs/ROADMAP.md section 2 on the new platform: exposure model
(notional, concentration by mint, creator wallet and shared dependency), loss
distributions from paper and replay history, expected shortfall and ruin
estimates, a Web3 dependency graph (programs, bridges, oracles, launchpads,
venues), and feeds for market data, on-chain state and news, including paid
sources whose licences allow this use. All feed content is untrusted data
(clause 7). Hedges are candidates in paper first and go through the same RISK
veto, tickets and live gate as any order.

### 2.7 Optional HFT module

A separately deployed, off-by-default module for users who run their own
low-latency infrastructure:

- The user deploys it in their own cloud account from an infrastructure
  template (AWS first), in the region closest to their chosen RPC provider. The
  desk never holds the user's cloud credentials or wallet keys; the desk-signer
  co-locates with the module and keeps clause 1 custody.
- It runs in paper and then shadow mode (decides and measures, sends nothing)
  before any live use, and live use needs the constitution amendment in
  RISKS.md section 2.
- It carries the manipulation limits in RISKS.md section 2 as code and tests.

## 3. Latency budget (HFT module)

Stages, each measured as p50, p99 and p99.9 over a stated window, from
timestamps taken through the Clock:

| Stage | From | To | Target |
|---|---|---|---|
| L1 ingest | feed frame received on the host | event on the bus | set from the Phase 0 baseline |
| L2 decide | event on the bus | intent from the core | set from the Phase 0 baseline, then compared after the core port |
| L3 risk | intent | RISK approve or veto | inside L2's budget |
| L4 sign | approved intent | signed transaction bytes | measured in shadow mode |
| L5 RPC | send call | RPC acknowledgement | p99 under 10 ms over 24 h from the user's host to the user's RPC endpoint |
| L6 land | RPC acknowledgement | transaction confirmed in a slot | measured and reported, never targeted |

L5 is the owner's sub-10 ms requirement. It depends on the user's region and
provider, which is why the module is user-deployed. Solana confirms in slots,
so a fast L5 does not by itself mean a fast or certain landing (L6); reports
show both so nobody mistakes one for the other.
