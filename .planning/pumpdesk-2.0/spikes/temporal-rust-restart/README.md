# Spike: a Temporal Rust workflow that survives a worker restart (issue #273)

Status: **builds, unit and replay tests pass, and the restart test passed against a real
Temporal dev server on 2026-12-23** (see "Run against a real server" below). It is still a
throwaway proof of concept: one run, one machine, a dev server with in-memory storage.

This is a first step toward the durable bot workflows in PumpDesk 2.0
(`../../ARCHITECTURE.md` section 2.4, `../../ROADMAP.md` phase 2.0-P5, requirements
P2-WF-01 to P2-WF-05). It is a throwaway proof of concept, not production code.

## What it will prove (once run against a server)

A workflow written with the official Temporal Rust SDK:

1. keeps going when the worker running it is killed with `SIGKILL` part way through, and a
   brand new worker process is started;
2. finishes with the correct result (the same one an uninterrupted run gives);
3. does **not** re-run steps that had already finished before the kill. Their results come
   back from the workflow's history instead.

That is exit criterion 1 of 2.0-P5 for a toy workflow, and a first taste of criterion 2
(history replay tests).

## What it has proved so far (no server)

- The crate compiles against the real SDK crates, and clippy (`-D warnings`) and rustfmt are
  clean.
- **Replay tests pass** (`tests/replay.rs`). These build workflow histories by hand, shaped like
  the ones the server records, and replay them through the SDK's `WorkflowReplayer` against the
  real workflow code. Replay is exactly how a fresh worker resumes a workflow whose old worker
  died, so these tests show the workflow code resumes deterministically from:
  - a clean 5-step history;
  - a history where the worker died after step 2 (a sticky workflow task timed out, a new
    worker took over, and the in-flight step 3 activity was retried as attempt 2);
  - the same with no timers;
  - that history after a JSON round trip (the path the run script uses).
  Negative controls show the replayer really checks: a history with a different activity type,
  a different activity id, or a missing step is rejected as nondeterministic.
- **Checker logic is unit tested** (16 tests): the expected-result maths, the history checker
  (each step scheduled once and completed once) and the progress-log checker (no step finished
  before the kill was started again).
- `run-restart-test.sh` refuses to run when nothing listens on `localhost:7233` (checked: it
  exits 2 with a clear message and creates nothing). Both binaries fail fast with
  "connection refused" when there is no server.

What has **not** been checked: anything that needs a server. The worker has never polled a
real task queue, no workflow has been started, no worker has been killed, and no history from a
real server has been replayed. The synthetic histories are our best model of what the server
writes; a real history may differ in detail (see Limits).

## Crates and versions

Pinned exactly in `Cargo.toml`:

| Crate | Version | Notes |
|---|---|---|
| temporalio-sdk | =1.4.0 | `default-features = false`, `features = ["envconfig"]` |
| temporalio-client | =1.4.0 | `envconfig` |
| temporalio-common | =1.4.0 | protobuf types for history checks and tests |
| temporalio-macros | =1.4.0 | `#[workflow]`, `#[activities]` |
| temporalio-workflow | =1.4.0 | needed directly because the macros expand to paths in it |
| futures | 0.3 (lock: 0.3.34) | same reason |
| tokio | 1 (lock: 1.55.0) | |
| serde / serde_json | 1 | |

Pulled in through the SDK (fixed by `Cargo.lock`): temporalio-sdk-core 0.13.0,
temporalio-protos 0.13.0, temporalio-common-wasm 1.4.0.

The SDK's `testing` feature is deliberately **not** enabled: it compiles in the ephemeral-server
code that downloads a Temporal server binary. The lock file contains no `reqwest`, `zip` or
`tar` crates.

`Cargo.lock` is included: 75 KB, 301 packages. It is reasonable to commit for a binary spike
and makes the build reproducible; drop it if the maintainer prefers.

Toolchain used: rustc 1.100.1, cargo 1.100.1 (the SDK needs Rust 1.92 or newer).

## Layout

```
Cargo.toml, Cargo.lock
src/lib.rs            constants (task queue, workflow id, type names)
src/model.rs          inputs/outputs, expected total (sum of squares)
src/workflow.rs       RestartSpikeWorkflow and the SpikeActivities::run_step activity
src/history_check.rs  checks a fetched history: each step scheduled once, completed once
src/progress_log.rs   checks the activity's side-effect log around the KILL marker
src/cli.rs            tiny flag parser
src/bin/worker.rs     restart-worker binary
src/bin/starter.rs    restart-starter binary: start, result, run, history, check-log, replay
tests/replay.rs       server-free replay tests
run-restart-test.sh   the kill-and-restart test (needs a running server)
```

## How the workflow works

`RestartSpikeWorkflow` (type name `RestartSpikeWorkflow`, task queue `pumpdesk-spike-restart`)
takes `{steps, step_sleep_ms, timer_ms}` (default 5, 3000, 2000). For each step it runs the
activity `pumpdesk_spike_step` with activity id `step-N` and a 10 s start-to-close timeout, then
waits on a durable timer before the next step. Each activity returns `N²` plus the worker's pid
and attempt number; the workflow returns the total (55 for 5 steps) and every step's output.

The activity is the only place with side effects. It appends `start step=N attempt=A pid=P`
and `done step=N ...` lines to the file named by `SPIKE_PROGRESS_LOG`. The test script adds a
`KILL pid=P` line right after it kills worker #1.

## Build (done, real result)

```
cd .planning/pumpdesk-2.0/spikes/temporal-rust-restart
export CARGO_TARGET_DIR=/data/administrator/tmp/temporal-rust-restart-target   # keep build output out of the repo
cargo build --locked
cargo test --locked
cargo clippy --locked --all-targets -- -D warnings
cargo fmt --check
```

Results on Forge (2026-12-22, 48 threads):

- `cargo build --locked` from a clean target dir: **succeeded** in 2 min 28 s (peak memory
  about 2.2 GB). Target dir about 3.4 GB; debug binaries about 415 MB each. It needs `protoc`
  and `cmake` on the machine (present on Forge) and fetches crates from crates.io the first time.
- `cargo test --locked`: **24 passed, 0 failed** (16 unit tests, 8 replay tests).
- `cargo clippy --locked --all-targets -- -D warnings`: clean.
- `cargo fmt --check`: clean.

## Run against a real server (done, 2026-12-23)

With the maintainer's approval, Temporal's own CLI (`temporal` 1.11.0, Server 1.33.0, from
github.com/temporalio/cli releases, checksum verified) was downloaded on the build machine,
outside the repository, and run as `temporal server start-dev --headless --ip 127.0.0.1
--port 7233` (in-memory storage). `./run-restart-test.sh` then ran once and printed `PASS`.
The server was stopped afterwards.

Trimmed real output:

```
[restart-test] SIGKILLed worker #1 (pid=154354) while it was running: start step=3 attempt=1 pid=154354
[restart-test] worker #2 pid=156104
result OK: total=55 over 5 steps, run by worker pids {154354, 156104}
  step-1: scheduled=1 completed=1 last_attempt=1
  step-2: scheduled=1 completed=1 last_attempt=1
  step-3: scheduled=1 completed=1 last_attempt=2
  step-4: scheduled=1 completed=1 last_attempt=1
  step-5: scheduled=1 completed=1 last_attempt=1
  timers_fired=4 workflow_task_timeouts=0 workflow_task_failures=0 completed=true
history OK: every step scheduled once and completed once
progress log OK: killed pid 154354; done before kill {1, 2} (each started once); done after kill {3, 4, 5}; in-flight step(s) retried {3}
replay OK: history.json is deterministic against this build's workflow code
[restart-test] PASS: workflow pumpdesk-spike-restart survived SIGKILL of worker pid 154354
```

What this shows: steps 1 and 2 ran once on the first worker and were not run again; step 3,
in flight at the kill, was retried once (attempt 2) on the new worker; steps 4 and 5 ran on
the new worker; the result matches an uninterrupted run; and the real history (55 events)
replays cleanly. The whole script took about 40 s. The real `history.json` is not committed
yet; adding it as a replay fixture is the first next step.

## Run procedure (needs a Temporal server)

1. A Temporal dev server must be listening on `localhost:7233` with the `default` namespace.
   How it is started is the maintainer's choice; this spike does not download or start one.
2. Build once, as above (the script itself builds with `--offline` so it never fetches
   anything).
3. Run:

   ```
   cd .planning/pumpdesk-2.0/spikes/temporal-rust-restart
   ./run-restart-test.sh
   ```

   It sets `TEMPORAL_ADDRESS=localhost:7233` and `TEMPORAL_NAMESPACE=default`, writes
   everything to `/tmp/temporal-rust-restart-run.<timestamp>/` (override with `RUN_DIR`), and:
   - starts worker #1 and the workflow (fixed workflow id `pumpdesk-spike-restart`);
   - waits until 2 steps are done and step 3's activity is mid-sleep, then `kill -9` worker #1;
   - starts worker #2;
   - checks the result is correct, saves the history to `history.json` and checks each step
     was scheduled once and completed once, checks the progress log shows steps 1 and 2 were
     never started again, and replays the saved history against the workflow code.

   It prints `PASS` and exits 0, or exits 1 (a check failed), 2 (no server, no build, or a run
   with that workflow id still open), or 3 (the kill landed just as a step finished; rerun).
   It should take roughly 40 to 60 s (an estimate, not measured): the activity that was in flight at the kill is retried
   only after its 10 s start-to-close timeout, and the dead worker's sticky task queue also
   has to time out.
4. Tunables: `STEPS`, `STEP_SLEEP_MS`, `TIMER_MS`, `KILL_AFTER_DONE`, `WORKFLOW_ID`,
   `RESULT_TIMEOUT_SECS`, `RUN_DIR`, `CARGO_TARGET_DIR`.
5. Manual use: `restart-worker` in one terminal, then
   `restart-starter run --steps 5` in another. `restart-starter replay --history FILE` replays
   any saved history without a server.

After the first passing run, copy `history.json` into `tests/fixtures/` and add a replay test
for it, so CI replays a real server history on every change (requirement P2-WF-04).

## Limits

- Run once against a dev server only (see above), not a production cluster. Real histories may differ from the synthetic ones in
  detail, for example extra metadata, a different sticky-queue timeout pattern, or a workflow
  task that fails rather than times out. The replay of the real saved history is the check that
  settles this.
- Connection settings come from the SDK's standard client config. Environment variables set by
  the script override a profile, but a local Temporal config file with TLS or an API key could
  still interfere, so run the test on a machine without one (not checked).
- The "not re-executed" check relies on the kill landing while an activity is sleeping. The
  script waits for that and detects the one race it cannot prevent (exit 3).
- An activity that was in flight when its worker died **is** run again (at-least-once). That is
  normal Temporal behaviour; real PumpDesk activities that touch the outside world need to be
  idempotent (for example keyed by workflow id plus step).
- Debug build only; no metrics, TLS, auth, or graceful shutdown. One workflow, one worker at a
  time. Activity file writes use blocking `std::fs` (fine for a spike).
- The SDK is young (1.x Rust SDK on a 0.x core). Expect API churn between minor versions; the
  exact pins keep this spike reproducible.

## Next steps toward durable bot workflows

1. Maintainer approves a dev server; run `run-restart-test.sh`; record the result here and
   commit the real `history.json` as a replay fixture.
2. Add the same kill test with the kill landing during a timer rather than an activity, and
   with several workflows in flight.
3. Run the replay tests in CI (they need no server).
4. Pick the first real workflow from 2.0-P5 (dataset recording and sealing, P2-WF-01): wrap the
   existing recorder steps as idempotent activities and check the sealed dataset hash matches an
   uninterrupted run after a kill.
5. Follow the Clock and seeded-RNG rules from ARCHITECTURE 2.4 in workflow code (no wall clock
   or random calls; use workflow time and deterministic seeds).
6. Decide Temporal Cloud vs self-hosted (RISKS Q7) before 2.0-P5 starts.
