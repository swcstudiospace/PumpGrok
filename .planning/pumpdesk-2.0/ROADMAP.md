# PumpDesk 2.0: phased roadmap (proposed)

Phase numbers here are local to this plan (2.0-P0 to 2.0-P9). Adoption gives
them final GSD numbers. Each phase closes the way v4 phases closed: canonical
commands exit 0, replay hash pairs recorded in CHANGELOG.md, receipts per PR,
and `run --mode live` exits 3 unless a later phase that a human approved says
otherwise.

Requirement ids refer to REQUIREMENTS.md. Risks and owner questions refer to
RISKS.md.

## Milestones

| Milestone | Phases | What the owner can see at the end |
|---|---|---|
| M1 Foundations | P0, P1, P2 | Baseline latency numbers; Bazel builds and tests the current desk; a go or no-go on Rattle backed by a measured spike |
| M2 Platform | P3, P4, P5, P6 | The paper desk running on Elixir/OTP with a Rattle core, same replay hashes as the Python desk, durable workflows |
| M3 Reach | P7, P8 | Muse, Dots and Discord on one agent API; the actuarial hedging layer in paper |
| M4 Speed and community (gated) | P9a, P9b | HFT module in shadow mode; profit-share design ready for legal review. Neither goes live inside this plan without the human gates in RISKS.md |

## 2.0-P0 Baseline and decisions

**Goal**: measure what exists before changing it, and record the decisions the
rest of the plan depends on.
**Depends on**: v5 closed (paper run and v5 audit done); owner decision 2026-12-21, RISKS.md Q1.
**Requirements**: P2-BASE-01, P2-BASE-02, P2-BASE-03
**Exit criteria**:
1. A latency report for the current Python desk in event mode over the smoke
   and soak fixtures: L1 to L3 (ARCHITECTURE section 3) as p50, p99, p99.9,
   with machine, Python version and fixture named.
2. ADRs drafted under `docs/adr/` (0005 onward) for: Bazel adoption, Rattle
   core with Rust fallback, Port default with NIF opt-in, Temporal off the hot
   path, OTP host. Each ADR lists the go/no-go gate that would reverse it.
3. Owner answers recorded for RISKS.md questions Q2 to Q4 (Rattle appetite,
   binding default, versioning); Q1 (sequencing) is already answered.

## 2.0-P1 Bazel monorepo foundation

**Goal**: Bazel builds and tests the current Python desk with no behaviour
change, and can host Rust, Rattle and Elixir targets.
**Depends on**: P0 ADR on Bazel.
**Requirements**: P2-BLD-01 to P2-BLD-06
**Exit criteria**:
1. `bazel test //...` runs the same pytest selection as `make test` and reports
   the same pass count; `make lint typecheck test audit` still exit 0.
2. Python dependencies come from the existing `uv.lock`; no second list.
3. A hello-world Rust target, a hello-world Rattle target (if the Rattle
   toolchain builds; see P2) and an Elixir target build in CI.
4. An Elixir build ADR picks `rules_elixir` or a wrapped `mix release` from a
   timed spike of both (RESEARCH R3.2).
5. Remote cache, if used, is write-restricted to CI (RESEARCH R1.9 warning).
6. smoke-10m and trading-smoke hashes unchanged.

## 2.0-P2 Rattle core spike (go/no-go)

**Goal**: prove or disprove, on this desk's own workload, that Rattle is worth
it, before anything depends on it.
**Depends on**: P1 (a Rattle toolchain that builds reproducibly in CI).
**Requirements**: P2-CORE-01 to P2-CORE-05
**Scope**: bonding-curve fill math and fee model v2 only.
**Exit criteria**:
1. The Rattle functions carry contracts for no overflow, fills within
   reserves and the documented rounding direction, and the proved build
   produces a verdict.
2. Differential test: zero mismatches against the Python functions over the
   replay fixtures and at least 1,000,000 property-generated input vectors
   (hypothesis seeds recorded).
3. Benchmark on one named x86-64 Linux machine, same inputs: Rattle O3, a Rust
   implementation of the same functions, and Python, each as p50 and p99 per
   call and as throughput.
4. Go/no-go recorded by the owner against the gate below.

**Go/no-go gate** (proposed thresholds; the owner may change them in P0):
- GO if the proved Rattle build passes 1 and 2, its p99 is within 1.5x of the
  Rust build's p99, and the toolchain built cleanly in CI on 5 consecutive runs.
- NO-GO falls back to Rust for the core: same functions, same frame format,
  contracts kept as property tests. Nothing above the core changes, because the
  binding is the same C ABI and frame format.

## 2.0-P3 Core expansion

**Goal**: the rest of the pure trading core in Rattle (or Rust on NO-GO).
**Depends on**: P2 decision.
**Requirements**: P2-CORE-06 to P2-CORE-09
**Exit criteria**:
1. RiskBudget, the pure RiskEngine checks, the reducer fold and baseline
   strategy evaluation ported, each with a differential test at zero
   mismatches.
2. With the core switched in, `pumpgrok verify --fixture smoke-10m` and the
   trading-smoke pin produce the same hashes as the Python core, twice in a
   row.
3. Contract coverage report: every exported core function lists its
   `requires`/`ensures`, or is marked unproved with a reason.

## 2.0-P4 Elixir/OTP host and bindings

**Goal**: the paper desk runs on OTP with Phoenix, calling the core through
the Port by default, with the NIF path built and measured.
**Depends on**: P3.
**Requirements**: P2-HOST-01 to P2-HOST-08
**Exit criteria**:
1. One full ten-seat replay cycle under OTP matches the Python desk's ledger
   hash on the smoke fixture.
2. Fault injection: the core process killed 100 times during a soak replay;
   every time the supervisor restarts it, no ledger row is lost or duplicated,
   and the final hash matches an undisturbed run.
3. Latching semantics carried over: KILL, FLOOR HALTED and BLIND tests pass
   against the OTP host.
4. Port versus NIF benchmark (round-trip p50, p99, p99.9) recorded; a NIF crash
   test documents that it takes the node down.
5. `/healthz`, `/readyz`, `/metrics` and doctor output match today's contracts.
6. `run --mode live` still exits 3.

## 2.0-P5 Durable workflows (Temporal Rust SDK)

**Goal**: recording, backtests, promotion, arm expiry and reports as durable
workflows, off the trading hot path.
**Depends on**: P4.
**Requirements**: P2-WF-01 to P2-WF-05
**Exit criteria**:
1. Each workflow survives its worker being killed mid-run and completes with
   the same result as an uninterrupted run.
2. Replay tests of workflow histories pass after a code change (determinism).
3. No workflow call sits between a feed event and an order intent (checked by
   a test over the call graph or the bus wiring).
4. Arm-record expiry fires within one minute of 168 hours in a fixture-clock
   test, and nothing but a human act creates an arm record.

## 2.0-P6 Hardening and cutover

**Goal**: the OTP desk replaces the Python desk as the default runtime.
**Depends on**: P5.
**Requirements**: P2-HOST-09, P2-SAFE-01 to P2-SAFE-04
**Exit criteria**:
1. A paper run of at least 14 days on the OTP desk alongside the Python desk on
   the same live feed, with daily reports compared; every difference explained.
2. Security review of the new surfaces (Port protocol, NIF, agent API, Temporal
   workers) at the repository's ASVS level, no open high findings.
3. Owner approves the cutover in writing (a PR approval).

## 2.0-P7 Agent API, Muse, Dots and Discord

**Goal**: bots use the desk through one contract.
**Depends on**: P4 (can start in parallel with P5 and P6).
**Requirements**: P2-BOT-01 to P2-BOT-06
**Exit criteria**:
1. OpenAPI contract published before implementation (ADR 0003); contract
   tests pass.
2. Muse completes a scripted read and paper session through tools; Dots
   completes the same session through chat commands.
3. Scope tests: no token or scope can arm live, change limits, move funds or
   post outside the allowlist.
4. The manipulation-name and notify-allowlist safety tests cover the new code.

## 2.0-P8 Actuarial hedging layer (paper)

**Goal**: docs/ROADMAP.md section 2 built in paper.
**Depends on**: P4; data licences for any paid source (Q6).
**Requirements**: P2-HEDGE-01 to P2-HEDGE-07
**Exit criteria**:
1. Exposure report per position and for the book, including shared-dependency
   concentration.
2. Expected shortfall at stated confidence levels and a ruin estimate, each
   with data window, sample size and known biases, from recorded data.
3. Hedge candidates evaluated on recorded data with cost and would-have-saved
   figures, no return claims.
4. Every feed parses with fail-closed models; malformed or stale input yields
   BLIND for the affected token.

## 2.0-P9a HFT module (paper and shadow)

**Goal**: an optional, user-deployed low-latency module that decides and
measures in shadow mode.
**Depends on**: P4 and P6; the Port versus NIF numbers from P4.
**Requirements**: P2-HFT-01 to P2-HFT-09
**Exit criteria**:
1. Infrastructure template deploys into a user's own AWS account in a chosen
   region; teardown removes everything; no desk-held cloud or wallet secret.
2. L5 measured: p99 under 10 ms over 24 hours from the deployed host to the
   user's RPC endpoint, or the report states the measured figure and why not.
3. L1 to L4 measured in shadow mode against the P0 baseline.
4. The manipulation limits in RISKS.md section 2 exist as tests and pass.
5. Live use is NOT part of this phase. It needs the amendment and the live
   gate (RISKS.md section 2).

## 2.0-P9b Strategy-leader profit share (design and legal gate)

**Goal**: a design and a terms-of-service brief ready for a lawyer, nothing
that takes fees or relays signals.
**Depends on**: owner engages legal counsel (Q5).
**Requirements**: P2-SHARE-01 to P2-SHARE-06
**Exit criteria**:
1. Design document: opt-in flow, commit-reveal track record, fee on realised
   gains with a high-water mark, conflict-of-interest controls, per-follower
   limits and spread-out execution.
2. A terms-of-service brief listing what counsel must decide and draft (not
   the terms themselves).
3. A drafted RISK_POLICY and constitution amendment for the owner, showing
   exactly which prohibited behaviours the programme would otherwise breach.
4. Build starts only after written legal advice and a human-approved amendment
   PR; until then strategy sharing carries no fees (docs/ROADMAP.md 3.1).
