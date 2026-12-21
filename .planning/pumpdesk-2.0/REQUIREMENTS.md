# PumpDesk 2.0: requirements (proposed)

Every requirement has a measurable acceptance check. Targets are engineering
measurements on named machines and fixtures, never trading results. Ids map to
phases in ROADMAP.md.

## Baseline (P0)

| Id | Requirement | Acceptance |
|---|---|---|
| P2-BASE-01 | Measure the current desk's L1 to L3 latency in event mode | Report with p50, p99, p99.9 per stage, machine, Python version and fixture; script committed so the run repeats |
| P2-BASE-02 | Record the architecture decisions as ADRs | ADRs 0005 onward merged, each with its reversal gate |
| P2-BASE-03 | Record owner answers to RISKS.md Q1 to Q4 (Q1 answered 2026-12-21: after v5) | Answers quoted with date in `.planning/STATE.md` |

## Build (P1)

| Id | Requirement | Acceptance |
|---|---|---|
| P2-BLD-01 | Bazel (bzlmod) builds and tests the Python desk | `bazel test //...` pass count equals `make test` pass count on the same commit |
| P2-BLD-02 | One source of Python dependencies | Bazel resolves from `uv.lock`; a test fails if a Bazel-only pin appears |
| P2-BLD-03 | Hermetic toolchains | Python, Rust, Erlang/OTP and Elixir versions pinned in `MODULE.bazel`; a clean CI runner builds with no host toolchain |
| P2-BLD-04 | Rattle targets build in CI | A Rattle crate builds proved and unproved on 5 consecutive CI runs |
| P2-BLD-05 | Elixir build path chosen by measurement | ADR records build time and incremental rebuild time for both options |
| P2-BLD-06 | Cache safety | Remote cache writable only by CI; documented in SECURITY.md |

## Core (P2, P3)

| Id | Requirement | Acceptance |
|---|---|---|
| P2-CORE-01 | Curve fill and fee math in Rattle with contracts | Proved build verdict lists no axioms beyond the documented ones |
| P2-CORE-02 | Differential parity with the Python core | 0 mismatches over replay fixtures plus at least 1,000,000 generated vectors per function |
| P2-CORE-03 | Measured speed | Benchmark table: Rattle O3, Rust, Python; p50, p99 per call and throughput on one named machine |
| P2-CORE-04 | Go/no-go on Rattle | Owner decision recorded against the P2 gate |
| P2-CORE-05 | Fixed binary frame format | Spec in `docs/`; fuzz test of the decoder on both sides for 1 hour with no crash |
| P2-CORE-06 | Risk checks in the core | Every RiskEngine refusal reason reproduced with a fixture test |
| P2-CORE-07 | Reducer fold in the core | Folding the smoke-10m ledger gives the same state as Python |
| P2-CORE-08 | Replay hashes unchanged with the core switched in | smoke-10m and trading-smoke hashes equal the pins, twice in a row |
| P2-CORE-09 | Contract coverage report | Every exported function: contracts listed or marked unproved with a reason |

## Host (P4, P6)

| Id | Requirement | Acceptance |
|---|---|---|
| P2-HOST-01 | OTP supervision tree for seats, feeds, bus, recorder, api | A seat crash restarts that seat only (test) |
| P2-HOST-02 | Port binding is the default | Config default is `port`; parity test passes |
| P2-HOST-03 | NIF binding is opt-in | Built via Rustler over the C ABI; dirty scheduler for any call whose p99.9 exceeds 1 ms |
| P2-HOST-04 | Binding parity | Same replay through Port and NIF gives the same ledger hash |
| P2-HOST-05 | Core crash recovery | 100 killed core processes during a soak replay; no lost or duplicated row; final hash equals an undisturbed run |
| P2-HOST-06 | Latches carried over | KILL, FLOOR HALTED, BLIND and single-send tests pass on the OTP host |
| P2-HOST-07 | Health and metrics contracts kept | `/healthz`, `/readyz`, `/metrics`, doctor sections match today's schema tests |
| P2-HOST-08 | Clock rule kept | A test bars wall-clock reads in Elixir decision modules and the core |
| P2-HOST-09 | Cutover by evidence | 14-day side-by-side paper run; every daily-report difference explained |

## Workflows (P5)

| Id | Requirement | Acceptance |
|---|---|---|
| P2-WF-01 | Recording and sealing as a workflow | Worker kill mid-run; sealed dataset hash equals an uninterrupted run |
| P2-WF-02 | Backtest and promotion lifecycle as workflows | Stage order BACKTEST, PAPER, LIVE_ELIGIBLE never skipped (test) |
| P2-WF-03 | Arm-record lifecycle | Expiry fires within 1 minute of 168 h on a fixture clock; only a human act creates one |
| P2-WF-04 | Determinism | Workflow history replay tests pass in CI on every change |
| P2-WF-05 | Off the hot path | Test shows no workflow call between a feed event and an order intent |

## Bots (P7)

| Id | Requirement | Acceptance |
|---|---|---|
| P2-BOT-01 | Contract-first agent API | OpenAPI file merged before handlers; contract tests pass |
| P2-BOT-02 | Least-privilege scopes | Tests: no scope can arm, change limits, move funds or post outside the allowlist |
| P2-BOT-03 | Muse tools | Scripted read and paper session passes |
| P2-BOT-04 | Dots chat commands | Same session passes through one-command-one-call mapping |
| P2-BOT-05 | Discord surface inside policy | Posts only via `notify.alert` to allowlisted channels; safety tests extended |
| P2-BOT-06 | Untrusted input | Bot and Discord text treated as data; prompt-injection fixtures refused |

## Hedging (P8)

| Id | Requirement | Acceptance |
|---|---|---|
| P2-HEDGE-01 | Exposure report | Per position and book: notional, mint, creator wallet, shared dependency |
| P2-HEDGE-02 | Web3 dependency graph | Programs, bridges, oracles, launchpads, venues per token, sourced and timestamped |
| P2-HEDGE-03 | Tail measures | Expected shortfall at stated levels and a ruin estimate, with window, sample size, biases |
| P2-HEDGE-04 | Market, on-chain and news feeds | Each feed has a fail-closed parser and freshness metric; stale input yields BLIND |
| P2-HEDGE-05 | Paid sources | A licence note per paid source confirming the use is allowed, before integration |
| P2-HEDGE-06 | Hedge candidates in paper | Scored against the exposure model; go through RISK veto and tickets |
| P2-HEDGE-07 | Hedge effectiveness | Cost and would-have-saved on recorded data; no return claims |

## HFT module (P9a)

| Id | Requirement | Acceptance |
|---|---|---|
| P2-HFT-01 | Off by default, separately deployed | Not built into the default image; enabling it needs an explicit config and deployment |
| P2-HFT-02 | User-owned infrastructure | Template deploys into the user's own AWS account; teardown leaves nothing; desk holds no cloud or wallet secret |
| P2-HFT-03 | RPC round trip | L5 p99 under 10 ms over 24 h from the deployed host to the user's RPC, or the measured figure reported with the reason |
| P2-HFT-04 | Full latency report | L1 to L6 as p50, p99, p99.9; L6 reported, never targeted |
| P2-HFT-05 | Shadow mode first | Decides and measures with zero sends; a test asserts no send path is reachable in shadow mode |
| P2-HFT-06 | Manipulation limits as code | Every limit in RISKS.md section 2 has a test |
| P2-HFT-07 | Kill switch | Kill or FLOOR HALTED stops new HFT intents within one decision cycle (test with fixture clock) |
| P2-HFT-08 | Signer custody | Co-located desk-signer keeps clause 1: own uid, key never logged or sent |
| P2-HFT-09 | Live only through the human gates | Live needs the amendment PR approved by a human and the live gate; until then live exits 3 |

## Profit share (P9b)

| Id | Requirement | Acceptance |
|---|---|---|
| P2-SHARE-01 | Opt-in design | Off by default; joining requires accepting terms; stopping takes one action |
| P2-SHARE-02 | Verifiable private track record | Commit-reveal: each signal hashed and timestamped before outcome, revealed later |
| P2-SHARE-03 | Fee only on realised gains | High-water mark; never on deposits or losses; settlement window stated |
| P2-SHARE-04 | Conflict controls | Leader cannot see follower orders before they fill; signal delay and position disclosure designed |
| P2-SHARE-05 | Boundary controls | Per-follower limits and spread-out execution so followers do not buy in concert |
| P2-SHARE-06 | Legal and policy gate | Written legal advice and a human-approved amendment PR exist before any build |

## Safety across phases

| Id | Requirement | Acceptance |
|---|---|---|
| P2-SAFE-01 | Live refused by default | `run --mode live` exits 3 on every default start, on both runtimes |
| P2-SAFE-02 | No keys in the desk | AST and grep guards extended to Elixir, Rust and Rattle sources |
| P2-SAFE-03 | Ownership | Every new path has one owning seat in `ownership.yaml`; G-1 passes |
| P2-SAFE-04 | Security review | No open high finding on new surfaces at cutover |
