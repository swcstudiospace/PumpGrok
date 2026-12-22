#!/usr/bin/env bash
# PumpDesk 2.0 spike (issue #273): prove a Temporal Rust workflow survives a worker SIGKILL.
#
# Needs: a Temporal dev server ALREADY listening on localhost:7233 (namespace "default").
# This script never downloads or starts a server, and builds with `cargo --offline`, so it
# fetches nothing from the network. Build once beforehand (see README.md).
#
# What it does:
#   1. Refuses to run unless something answers on localhost:7233.
#   2. Starts worker #1, starts the workflow with a fixed workflow id.
#   3. Waits until at least KILL_AFTER_DONE steps are done and another step's activity is
#      mid-sleep, then kills worker #1 with SIGKILL and writes a KILL marker to the log.
#   4. Starts worker #2 (a fresh process).
#   5. Checks: the workflow result is correct; history shows every step's activity scheduled
#      once and completed once; the progress log shows steps finished before the kill were
#      never started again; the saved history replays against the workflow code.
#
# Exit codes: 0 pass, 1 check failed, 2 precondition not met (no server, no build, open run),
#             3 kill timing race (rerun).
#
# Tunables (env): STEPS=5 STEP_SLEEP_MS=3000 TIMER_MS=2000 KILL_AFTER_DONE=2
#                 WORKFLOW_ID=pumpdesk-spike-restart RUN_DIR=/tmp/temporal-rust-restart-run.<ts>
#                 CARGO_TARGET_DIR=/data/administrator/tmp/temporal-rust-restart-target
#                 RESULT_TIMEOUT_SECS=180
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STEPS="${STEPS:-5}"
STEP_SLEEP_MS="${STEP_SLEEP_MS:-3000}"
TIMER_MS="${TIMER_MS:-2000}"
KILL_AFTER_DONE="${KILL_AFTER_DONE:-2}"
WORKFLOW_ID="${WORKFLOW_ID:-pumpdesk-spike-restart}"
RESULT_TIMEOUT_SECS="${RESULT_TIMEOUT_SECS:-180}"
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-/data/administrator/tmp/temporal-rust-restart-target}"
RUN_DIR="${RUN_DIR:-/tmp/temporal-rust-restart-run.$(date +%Y%m%d-%H%M%S)}"

# Point the SDK's standard client config at the local dev server explicitly.
export TEMPORAL_ADDRESS="localhost:7233"
export TEMPORAL_NAMESPACE="default"

say() { printf '[restart-test] %s\n' "$*"; }
die() { local code="$1"; shift; printf '[restart-test] FAIL: %s\n' "$*" >&2; exit "$code"; }

if (( KILL_AFTER_DONE < 1 || KILL_AFTER_DONE >= STEPS )); then
  die 2 "KILL_AFTER_DONE must be between 1 and STEPS-1 (got $KILL_AFTER_DONE, STEPS=$STEPS)"
fi

# 1. Server check: plain TCP connect via bash, nothing downloaded or started.
if ! timeout 3 bash -c 'exec 3<>/dev/tcp/127.0.0.1/7233' 2>/dev/null; then
  die 2 "nothing is listening on localhost:7233. Start a Temporal dev server first (this script will not download or start one)."
fi
say "a server answers on localhost:7233"

# Build offline: uses only crates already in the local cargo cache.
say "building (cargo --offline, target dir $CARGO_TARGET_DIR)"
if ! (cd "$HERE" && cargo build --locked --offline --bins >/dev/null 2>&1); then
  die 2 "offline build failed. Run 'cargo build --locked' in $HERE once (needs crates.io) and retry."
fi
WORKER_BIN="$CARGO_TARGET_DIR/debug/restart-worker"
STARTER_BIN="$CARGO_TARGET_DIR/debug/restart-starter"
[[ -x "$WORKER_BIN" && -x "$STARTER_BIN" ]] || die 2 "binaries not found under $CARGO_TARGET_DIR/debug"

mkdir -p "$RUN_DIR"
LOG="$RUN_DIR/progress.log"
: > "$LOG"
export SPIKE_PROGRESS_LOG="$LOG"
say "run dir: $RUN_DIR"

W1=""; W2=""
cleanup() {
  for p in "$W1" "$W2"; do
    if [[ -n "$p" ]] && kill -0 "$p" 2>/dev/null; then kill -TERM "$p" 2>/dev/null || true; fi
  done
}
trap cleanup EXIT

FLAGS=(--workflow-id "$WORKFLOW_ID" --steps "$STEPS" --step-sleep-ms "$STEP_SLEEP_MS" --timer-ms "$TIMER_MS")

# 2. Worker #1 and workflow start.
"$WORKER_BIN" > "$RUN_DIR/worker1.out" 2>&1 &
W1=$!
say "worker #1 pid=$W1"
sleep 2
kill -0 "$W1" 2>/dev/null || die 2 "worker #1 exited early; see $RUN_DIR/worker1.out"

if ! "$STARTER_BIN" start "${FLAGS[@]}" | tee "$RUN_DIR/start.out"; then
  die 2 "could not start workflow $WORKFLOW_ID (a run with this id may still be open; set WORKFLOW_ID or terminate it)"
fi

# 3. Wait until KILL_AFTER_DONE steps are done and the newest log line is a 'start'
#    (an activity is mid-sleep), then SIGKILL worker #1.
done_count() { grep -c '^done ' "$LOG" || true; }
deadline=$(( SECONDS + 120 ))
while :; do
  (( SECONDS < deadline )) || die 1 "timed out waiting for $KILL_AFTER_DONE steps to finish on worker #1"
  kill -0 "$W1" 2>/dev/null || die 1 "worker #1 died on its own; see $RUN_DIR/worker1.out"
  if (( $(done_count) >= KILL_AFTER_DONE )) && [[ "$(tail -n 1 "$LOG")" == start* ]]; then
    break
  fi
  sleep 0.2
done
lines_before=$(wc -l < "$LOG")
last_line=$(tail -n 1 "$LOG")
kill -KILL "$W1"
while kill -0 "$W1" 2>/dev/null; do sleep 0.05; done
wait "$W1" 2>/dev/null || true
lines_after=$(wc -l < "$LOG")
if (( lines_after != lines_before )); then
  die 3 "a step finished between the check and the kill (log grew $lines_before -> $lines_after); rerun"
fi
echo "KILL pid=$W1" >> "$LOG"
say "SIGKILLed worker #1 (pid=$W1) while it was running: $last_line"
KILLED="$W1"; W1=""

# 4. Fresh worker #2.
"$WORKER_BIN" > "$RUN_DIR/worker2.out" 2>&1 &
W2=$!
say "worker #2 pid=$W2"

# 5. Checks.
fail=0
say "waiting for the workflow result (up to ${RESULT_TIMEOUT_SECS}s; the in-flight activity is retried after its 10s start-to-close timeout)"
"$STARTER_BIN" result "${FLAGS[@]}" --timeout-secs "$RESULT_TIMEOUT_SECS" | tee "$RUN_DIR/result.out" || fail=1
"$STARTER_BIN" history "${FLAGS[@]}" --out "$RUN_DIR/history.json" | tee "$RUN_DIR/history.out" || fail=1
"$STARTER_BIN" check-log --log "$LOG" --steps "$STEPS" | tee "$RUN_DIR/check-log.out" || fail=1
if [[ -s "$RUN_DIR/history.json" ]]; then
  "$STARTER_BIN" replay --history "$RUN_DIR/history.json" | tee "$RUN_DIR/replay.out" || fail=1
else
  say "no history saved, skipping replay"; fail=1
fi

say "progress log:"; sed 's/^/    /' "$LOG"
if (( fail )); then
  die 1 "one or more checks failed (killed pid $KILLED); artifacts in $RUN_DIR"
fi
say "PASS: workflow $WORKFLOW_ID survived SIGKILL of worker pid $KILLED; artifacts in $RUN_DIR"
