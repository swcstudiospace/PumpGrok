# PumpDesk 2.0: research the plan rests on

Each fact names its source and the date it was read. Facts marked
[UNVERIFIED] are working assumptions that a phase must confirm before it
relies on them.

## R1. Rattle (anthropics/rattle)

Read 2026-12-21 from the repository README and
`rattle/compiler/backend/abi/ffi/README.md`, `rattle/docs/GUIDE.md` and
`rattle/docs/REFERENCE.md` in a clone of the upstream repository.

- R1.1 Status: "Research preview. Not maintained and not accepting
  contributions." The README warns it is not security audited and says "Please
  do not use either [AnTT or Rattle] for production use cases." Known holes
  exist in AnTT and Rattle.
- R1.2 Language: Rust-like syntax, type system, MIR and standard library, with
  dependent-type contracts (`requires`, `ensures`) written in AnTT. Proofs
  reach the executable's bytes against a formal x86-64 and Linux model whose
  match with real hardware is tested, not proved.
- R1.3 Speed claims: a self-hosted, verified O3 backend "competitive with LLVM
  O3"; a verified zlib about 1.5x libdeflate and a ray tracer competitive with
  industry tracers, both marked preliminary. No trading-workload benchmark
  exists. "Faster than Rust" is therefore a hypothesis for this plan, measured
  in Phase 2, not a fact.
- R1.4 Target: x86-64 Linux only ("We currently only support x86-64 Linux with
  no glibc"). No macOS or ARM (for example AWS Graviton) target.
- R1.5 FFI exists in both directions: `extern "C"` imports and exports
  (`#[unsafe(no_mangle)] pub extern "C" fn`), `extern "Rust"` imports with
  `rattle shims` generating checked Rust wrappers, `#[repr(C)]` structs, slices
  as pointer plus length.
- R1.6 A crate with exports and no `main` is a library; its image may be "any
  shared object that stays loaded" (link with `-z nodelete`). Each shared
  object has its own heap. A panic ends the process. Foreign code must not
  unwind past a Rattle frame.
- R1.7 Proof boundary: "A program that foreign code calls into needs
  `proved = False`", and calling a foreign function takes its contract as an
  axiom with "no theorem cover[ing] the resulting executable". So a Rattle core
  loaded into the BEAM as a NIF gets no executable-level proof. A standalone
  Rattle executable that talks to the host over a pipe (a Port) can keep it.
- R1.8 Library gaps: no procedural macros, build scripts or package manager;
  the standard library "can't start a process"; `os::linux` lacks `mmap` and
  `io_uring`; most library modules lack functional contracts. Earlier project
  research (programming channel, 2026-12-21) found no TLS or JSON in the
  standard library. `std` has `net`, `io` and `fs` modules.
- R1.9 Build: Rattle assumes "a monorepo-like setup driven by Bazel"; crates
  are Bazel rules (`rattle_binary`, `rattle_exports`, `rattle_join`). The
  README warns not to share AnTT's or Bazel's cache with untrusted people or
  jobs.
- R1.10 Toolchain state for this project: a bootstrap build of the compiler
  started on the VPS (2026-12-21 14:14 UTC) and on the RunPod pod (15:59 UTC);
  neither result is recorded here yet [UNVERIFIED that it completes].

## R2. Temporal

- R2.1 The Temporal Rust SDK was announced generally available on 2026-09-23
  (temporal.io blog, "Build durable applications in Rust: the Temporal Rust SDK
  is now generally available", read 2026-12-21). Crates: `temporalio-sdk`,
  `temporalio-client`, `temporalio-macros`. Works with Temporal Cloud and
  self-hosted Temporal.
- R2.2 Its nondeterminism detector "cannot catch every change in polling
  order" and does not catch synchronous calls such as `SystemTime::now()` or
  `rand::random()`. The desk's existing Clock and seeded-RNG rules (R27 to R29,
  ADR 0002) carry over to workflow code.
- R2.3 No official Elixir SDK is named on that page [UNVERIFIED for other
  sources]. The plan therefore runs workflow workers in Rust and has the
  Elixir host start and signal workflows through a small Rust client, not
  through an Elixir SDK.
- R2.4 Workflow steps round-trip through the Temporal server. They belong off
  the trading hot path [UNVERIFIED latency figures; Phase 6 measures them].

## R3. Bazel and the languages

- R3.1 Rattle is Bazel-native (R1.9). Python (`rules_python`), Rust
  (`rules_rust`) and C/C++ have maintained Bazel rules [UNVERIFIED versions;
  Phase 1 pins them].
- R3.2 Elixir under Bazel is the weak point: the Bazel Central Registry lists
  `rules_elixir` 1.1.0 as published about two years ago (registry.bazel.build,
  read 2026-12-21), and RabbitMQ, its main user, has since moved its own build
  off Bazel [UNVERIFIED reason]. Phase 1 spikes two options: `rules_elixir`,
  or a hermetic Erlang/OTP and Elixir toolchain with `mix release` wrapped in a
  Bazel rule.
- R3.3 The repository already pins Python 3.12 with `uv.lock`; the Bazel build
  must consume that lock, not a second dependency list.

## R4. BEAM native code

- R4.1 A NIF runs inside the BEAM OS process: a crash or memory error in it
  takes the whole node down, and a NIF that runs long blocks a scheduler unless
  it runs on a dirty scheduler. A Port runs a separate OS process; its crash is
  an exit message the supervisor can handle. (Standard Erlang/OTP behaviour;
  Phase 4 re-reads the OTP documentation for the pinned OTP version.)
- R4.2 Rustler is the usual Rust SDK for writing NIFs. A Rustler crate can link
  a Rattle shared object through the C ABI (R1.5, R1.6) [UNVERIFIED end to end;
  Phase 4 spike].

## R5. Desk facts this plan builds on (main at 968b5be, 2026-12-21)

- R5.1 Supervisor tick is `TICK_S = 1.0` in
  `src/pumpgrok/supervisor/scheduler/supervisor.py`; event mode exists
  (`--wake-mode event`). No latency budget below one second is measured today.
- R5.2 Money is integer lamports, ratios are `Decimal`, time comes from the
  injected Clock (CLAUDE.md conventions; ADR 0002).
- R5.3 Replay determinism pins: smoke-10m and trading-smoke `events.hash`
  (`tests/replay/test_replay_hash_pin.py`, `tests/replay/test_trading_smoke_pin.py`).
- R5.4 Live path: a gate-first live adapter and a segregated
  `services/desk-signer` exist; the nine-precondition gate keeps live off
  (`docs/LIVE_READINESS.md`). Constitution clause 2 caps an arm record at
  1.0 SOL notional and 168 hours; clause 3 is the single-send, no-auto-retry
  rule.
- R5.5 The manipulation boundary (`docs/RISK_POLICY.md` 4.1) prohibits
  coordinated buying, wash trading, volume generation, shilling, social
  posting (Discord included; `notify.alert` to an allowlist is the only
  exception), spoofing, layering, front-running of desk-adjacent flow and
  launch-bundle participation.
- R5.6 Hedging is not built; the desk limits losses but takes no offsetting
  positions (`docs/ROADMAP.md` section 1).
