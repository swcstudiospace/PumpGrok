# Spike: supervise a crashing Port (issue #271)

Status: spike for the PumpDesk 2.0 plan (proposed, not adopted). It builds
nothing for the running desk and changes no 0.1.0 code. Everything lives in
this folder.

## Question

ARCHITECTURE.md section 2.2 picks "Port by default, NIF opt-in": the trading
core runs as a separate OS process, so that when it crashes "the supervisor
gets an exit and restarts the core; seats keep running". This spike checks
that claim on a real BEAM with a real external process before any Rattle code
exists.

## What it proves

All with ExUnit tests in `test/port_spike_test.exs` (8 tests):

1. **Round trip.** A request crosses the Port and comes back: `ping` gives
   `pong`, an integer `add` gives the sum, and a sum past `u64` comes back as a
   refused `overflow` error rather than a wrong number. 200 more pings reuse
   the same OS process.
2. **Restart after a crash, three ways.** After each one the supervisor starts
   a new core with a different OS pid, the old OS pid is gone, and requests
   work again:
   - clean non-zero exit (the core exits with status 3);
   - `kill -9` of the core's OS pid from outside (the BEAM reports status 137,
     that is 128 + signal 9);
   - a hung core that stops answering: the host gives up after its reply
     timeout, kills the old process, and the supervisor starts a new one.
   A caller whose request was in flight gets `{:error, {:core_exited, 3}}` or
   `{:error, :timeout}`, never a hang.
3. **The host stays up.** Through every crash above, the BEAM OS pid, the top
   supervisor pid, the core supervisor pid and a sibling "seat" process pid do
   not change, and the application stays started. The seat sees every core
   start and exit event while it keeps running. Stopping the application
   closes the Port and leaves no core OS process behind.
4. **Crash loops are bounded, as designed below.** Four crashes inside 5
   seconds make the core supervisor give up; the top supervisor restarts the
   core subtree once (new core supervisor pid, same top supervisor and seat).
   A second give-up inside 60 seconds stops the application; the BEAM node
   stays up and no core OS process is left over.

## What it does not prove

- **NIF crashes are not tested.** There is no NIF here. The plan's claim that
  a NIF crash takes the node down (R4.1) is standard BEAM behaviour, still to
  be shown by the Phase 2.0-P4 "NIF crash test".
- **The core is a Python stub**, `priv/core_stub.py`, not a Rattle executable.
  It proves the host side only. Nothing here says Rattle can read and write
  the frames, or how fast a proved executable starts.
- **No ledger or replay.** P2-HOST-05 asks for 100 kills during a soak replay
  with no lost or duplicated ledger row. This spike has no ledger, so it shows
  the restart, not exactly-once delivery across it. A request in flight when
  the core dies is answered with an error and is not retried.
- **No latching.** The plan's halts that only a human clears (KILL, FLOOR
  HALTED, BLIND) are not modelled.
- **Linux only.** The orphan check reads `/proc`.
- The round-trip timing below is for the stub over a pipe on one machine, not
  a P4 benchmark.

## Design

```
PortSpike.Supervisor          one_for_one, 1 restart in 60 s
├── PortSpike.Events          Registry: {:started, os_pid}, {:exited, os_pid, status}
├── PortSpike.Seat            stand-in for a seat that must stay up
└── PortSpike.CoreSupervisor  one_for_one, 3 restarts in 5 s
    └── PortSpike.Core        GenServer that owns the Port
```

- `PortSpike.Core` opens the Port with `{:spawn_executable, python3}`,
  `{:packet, 4}`, `:binary` and `:exit_status`. When the external process
  exits for any reason, the GenServer receives `{port, {:exit_status, s}}` and
  **stops with reason `{:core_exited, s}`**. It does not reopen the Port
  itself: the restart policy lives in one place, the supervisor, which starts
  a fresh GenServer and so a fresh OS process.
- One request at a time: the GenServer writes a frame and waits for its reply
  inside `handle_call`, with a reply timeout (5 s by default). A reply can
  never go to the wrong caller. If the core dies mid-request, the caller gets
  the error first and then the GenServer stops (`{:stop, reason, reply,
  state}`).
- A core that hangs is treated as a crash. The GenServer traps exits, so
  `terminate/2` always runs: it closes the Port (a healthy core then sees EOF
  on stdin and exits 0) and, if the process is still there after 500 ms,
  kills it with `kill -9`.
- Frames: a 4-byte length, then a payload of one opcode byte and unsigned
  little-endian integers, no floats (ARCHITECTURE.md section 2.1). Note: the
  BEAM's built-in `{:packet, 4}` writes the **length** big-endian. If the
  Rattle core's frame format fixes a little-endian length, the host must frame
  by hand (`{:packet, 0}` or `:stream` plus a small decoder) instead.

### Crash loops

Restart limits are in `config/config.exs`:

| Level | Limit | What happens past it |
|---|---|---|
| `CoreSupervisor` | 3 restarts in 5 s | It exits with `:shutdown`. The top supervisor restarts the core subtree with a new core supervisor. Seats are untouched. |
| `PortSpike.Supervisor` (top) | 1 restart in 60 s | A second core give-up inside 60 s makes the top supervisor exit, which stops the application. |

What "stops the application" means depends on how it was started. Under
`mix test` the application is `:temporary`: it stops, the BEAM keeps running,
and the log shows `Application port_spike exited: shutdown`. In a release it
would normally be `:permanent`, and then the whole node stops, so the service
manager (systemd) restarts it or a human looks. For PumpDesk this is the place
where a latch belongs: a core that will not stay up should halt the desk until
a human clears it, not restart forever. The numbers (3 in 5 s, 1 in 60 s) are
spike defaults, not a proposal.

## How it maps to the 2.0 plan

| Plan item | This spike |
|---|---|
| ARCHITECTURE 2.2, Port row "Crash: supervisor gets an exit and restarts the core; seats keep running" | Tests (2) and (3): exit, kill -9 and hang all restart the core; seat and supervisor pids unchanged |
| ARCHITECTURE 2.3, "restarts a failed seat without touching the others" | The core subtree restarts alone; the sibling seat keeps its pid |
| ARCHITECTURE 2.1, "length-prefixed, little-endian integers, no floats" | Payload integers are little-endian `u64`; see the length-prefix note above |
| ARCHITECTURE 2.1, "no overflow in lamport arithmetic" | The stub refuses a `u64` overflow and the host reports it as an error |
| P2-HOST-02, Port binding is the default | Only the Port binding exists here |
| P2-HOST-05, core crash recovery (100 kills, no lost or duplicated row) | Restart part only; no ledger, no soak |
| ROADMAP 2.0-P4 exit criterion 4, Port vs NIF benchmark | A rough Port-only number (below); no NIF |
| RESEARCH R4.1, a Port's crash is an exit message the supervisor can handle | Confirmed on OTP 29.2.1 |

## Commands

From this folder. The build goes outside the repository so no build output
lands in the tree:

```sh
source /data/dev/env.sh                       # Forge: puts OTP 29 and Elixir 1.20 first on PATH
export MIX_BUILD_PATH=/tmp/port-spike-build   # any path outside the repo
mix test                                      # the 8 tests
mix test --trace --seed 0                     # same, one line per test, fixed order
mix run bench/roundtrip.exs                   # rough Port round-trip timing
```

No dependencies: no Hex, no rebar, nothing to fetch. `python3` must be on
PATH (standard library only). Without `MIX_BUILD_PATH`, mix writes `_build/`
here; do not commit it.

## Versions used

Run on the Forge server, 2026-12-22:

- Erlang/OTP 29.2.1 (`/data/dev/erlang/29`)
- Elixir 1.20.5, compiled with OTP 29 (`/data/dev/elixir`)
- Python 3.14.4 for the stub
- Linux 7.0.0-22-generic, x86-64, 48 threads

Note: plain `/usr/bin/elixir` on Forge is Elixir 1.18.3 on OTP 27; source
`/data/dev/env.sh` first to get the versions above. The project asks for
Elixir `~> 1.18`, so it should also build there, but that was not tested.

## Test output (trimmed)

```
$ mix test --trace --seed 0
Running ExUnit with seed: 0, max_cases: 1

PortSpikeTest [test/port_spike_test.exs]
  * test (1) round trip ping, integer add and a refused overflow come back from the external process (77.7ms)
  * test (2) restart after the external process crashes clean non-zero exit: new OS pid, requests work again (89.2ms)
  * test (2) restart after the external process crashes kill -9 of the OS pid from outside: new OS pid, requests work again (80.4ms)
  * test (2) restart after the external process crashes hung core: reply timeout, the old process is killed, a new one answers (963.7ms)
  * test (3) the host stays up mixed crashes inside the restart budget leave every host pid unchanged (100.3ms)
  * test (3) the host stays up stopping the application closes the Port and leaves no core OS process (71.9ms)
  * test (4) crash loops beyond max_restarts 4 crashes in 5 s: the core supervisor gives up, the top supervisor restarts it once (144.8ms)
  * test (4) crash loops beyond max_restarts a second give-up within 60 s stops the application; the BEAM stays up, no orphans (248.1ms)

Finished in 2.1 seconds (0.00s async, 2.1s sync)

Result: 8 passed
```

Repeat runs: 30 back-to-back `mix test` runs with random seeds, 30 passed,
0 failed (about 2 s each).

`mix compile --force --warnings-as-errors` is clean.

Rough round trip, 10,000 pings to the Python stub after 500 warm-up pings:

```
Port round trip, 10000 pings to the Python stub (microseconds):
  p50   28.9
  p99   61.6
  p99.9 126.5
  max   387.6
```

One run, one machine, a Python stub on the other end. It says the pipe itself
is in the tens of microseconds here; it is not a P4 measurement.

## Limits

- The orphan check and the hung-core kill use the OS pid from
  `Port.info(port, :os_pid)` and `/proc`. In principle the OS could reuse that
  pid between the check and the kill; the window is about 500 ms. A production
  host would put the core in its own process group or cgroup, or use a small
  wrapper that dies with the BEAM.
- Not tested: what happens to the core when the BEAM itself is killed with
  `kill -9`. The expectation is that the core's stdin reaches EOF and the
  stub exits, as it does when the host closes the Port (tested). A core that
  ignores stdin would be left running, so the real core must exit on EOF too
  (or the wrapper above handles it).
- One core instance and one request at a time. The plan says "one per core
  instance"; a pool of cores under the same supervisor is not shown.
- Restart limits are spike defaults, not tuned.

## Next steps

1. Swap the stub for a minimal Rattle executable that speaks the same frames,
   once the Rattle toolchain can build one on Forge, and rerun these tests
   unchanged.
2. Decide the length-prefix byte order for the core frame format (keep
   `{:packet, 4}` big-endian, or frame by hand for little-endian).
3. Add a ledger stub and the P2-HOST-05 soak: kill the core 100 times during a
   replay and check no row is lost or duplicated. That needs request ids and a
   replay-from-last-acknowledged rule, which this spike does not have.
4. Model the latch: when the core subtree gives up, halt the desk until a
   human clears it (P2-HOST-06), instead of only stopping the application.
5. The P4 NIF crash test and the Port vs NIF benchmark (p50, p99, p99.9).

## Files

| Path | What |
|---|---|
| `mix.exs`, `config/config.exs` | Project and restart limits; no deps |
| `lib/port_spike/application.ex` | Top supervisor and tree |
| `lib/port_spike/core_supervisor.ex` | Core subtree supervisor |
| `lib/port_spike/core.ex` | GenServer that owns the Port |
| `lib/port_spike/seat.ex` | Sibling stand-in that must stay up |
| `lib/port_spike/events.ex` | Core start and exit events (Registry) |
| `priv/core_stub.py` | External stand-in for the core |
| `test/port_spike_test.exs` | The tests above |
| `bench/roundtrip.exs` | Rough round-trip timing |
