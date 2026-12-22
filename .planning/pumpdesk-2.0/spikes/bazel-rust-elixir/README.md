# Spike: one Bazel build for Rust and Elixir (issue #270)

A throwaway proof of concept for the PumpDesk 2.0 build plan
(`.planning/pumpdesk-2.0/`, requirements P2-BLD-01 to P2-BLD-03, risk RK-06).
It is a Bazel module of its own: nothing here is wired into the current
Python desk, and nothing outside this folder was changed.

## The command

From this folder, with the server's toolchains on `PATH`:

```sh
source /data/dev/env.sh   # puts rustc, elixir and erl on PATH
bazel test //...
```

`bazel` is Bazelisk; `.bazelversion` pins Bazel 9.4.0. `.bazelrc` sets
`--symlink_prefix=/`, so no `bazel-*` symlinks are written into the repo.

Result: both tests build and pass with that one command.

```
//elixir/hello:hello_test                                    PASSED in 0.9s
//rust/hello:hello_test                                      PASSED in 0.0s
Executed 2 out of 2 tests: 2 tests pass.
```

## What this proves, and what it does not

It proves:

- One `bazel test //...` builds a Rust library and an Elixir OTP application
  and runs a Rust unit test and an ExUnit test, in one Bazel module (bzlmod).
- Both rule sets come from the Bazel Central Registry: `rules_rust` for Rust,
  `rules_elixir` (with `rules_erlang`) for Elixir.
- `rules_elixir` 1.1.0 can still be made to work on Bazel 9.4 with Elixir
  1.20.5 and Erlang/OTP 29, but only with three fixes (see "What it took to
  make rules_elixir work"). There was no need to fall back to a plain shell
  test around `mix test`.
- A failing test fails the build: with the expected strings changed on
  purpose, both targets reported `FAILED` (ExUnit printed
  `Result: 0/1 passed` / `Failed: 1 test`). The change was then undone.

It does not prove:

- Hermetic toolchains (P2-BLD-03). Rust, Erlang/OTP and Elixir are the ones
  already installed on the build server, found by absolute path or on `PATH`.
  A clean CI runner without them would fail.
- Anything about Mix: there is no `mix.exs`, no Hex dependencies, no
  `mix release`. `rules_elixir` compiles `.ex` files with `elixirc` and runs
  test scripts with `elixir -r`. Phoenix and LiveView need Hex packages; that
  path is untested.
- Rust crates from crates.io (no `crate_universe` / `Cargo.lock`), Rust called
  from Elixir (NIF or Port), Python under Bazel, Rattle, remote caching or
  remote execution.
- That it works on macOS or Windows. `rules_elixir`'s test rule says
  `fail("not implemented")` on Windows.

## Versions actually used

From command output on the build server (Ubuntu, 2x Xeon E5-2697 v2,
48 threads), 23 December 2026 (Sydney time):

| Piece | Version | Where it came from |
| --- | --- | --- |
| Bazelisk | v1.31.0 | `bazelisk version` |
| Bazel | 9.4.0 | `bazel version` ("Build label: 9.4.0"), pinned in `.bazelversion` |
| Rust | rustc 1.100.1 (20ddd0171 2026-11-25) | host rustup "stable", `/data/dev/rustup/toolchains/stable-x86_64-unknown-linux-gnu` |
| Erlang/OTP | 29.2.1 (erts 17.1.4) | host install, `/data/dev/erlang/29`, found by `rules_erlang` |
| Elixir | 1.20.5 (compiled with Erlang/OTP 29) | host install, `/data/dev/elixir`, found by `rules_elixir` |
| C/C++ (linker for Rust) | gcc 15.2.0 | host, auto-configured by `rules_cc` |

Bazel modules, as resolved (`bazel mod graph`):

| Module | Version | Why |
| --- | --- | --- |
| rules_rust | 0.76.2 | Rust rules (asked for directly) |
| rules_elixir | 1.1.0 (patched, see below) | Elixir rules (asked for directly); the only version on the registry |
| rules_erlang | 3.16.0 | needed by rules_elixir |
| rules_go | 0.66.0 | asked for directly only to replace 0.41.0, see below |
| gazelle | 0.55.0 | asked for directly only to replace 0.33.0, see below |
| platforms | 1.1.0 | platform constraints for the Rust toolchain |
| rules_cc | 0.2.26 | transitive |
| rules_shell | 0.6.1 | transitive |
| bazel_skylib | 1.9.0 | transitive |

No compiler or SDK was downloaded: the Rust toolchain that `rules_rust`
would normally download, the Go SDK and the Elixir source build were never
fetched. Bazel only fetched the rule sets' own source (and the small
`tinyjson` crate that `rules_rust` builds its process wrapper from).

## Real test output (trimmed)

Rust (`//rust/hello:hello_test`):

```
running 1 test
test tests::greets_by_name ... ok

test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s
```

Elixir (`//elixir/hello:hello_test`):

```
+ /data/dev/elixir/bin/elixir -r test/hello_test.exs
Running ExUnit with seed: 144698, max_cases: 1

HelloTest [test/hello_test.exs]
  * test greets by name (1.4ms) [L#6]

Finished in 0.1 seconds (0.1s on load, 0.00s async, 0.00s sync)

Result: 1 passed
```

## Time taken

| Run | Wall time |
| --- | --- |
| After `bazel clean --expunge` (empty output base; Bazel's download cache already had the modules) | 15.3 s and 17.9 s (two runs), 174 actions |
| Same command again, nothing changed (results cached) | 0.8 s and 1.0 s |
| Same, tests forced to run again (`--nocache_test_results`) | 1.4 s and 1.5 s |

The very first fetch of the modules over the network was not timed
separately; it happened while the spike was being put together.

## What it took to make rules_elixir work

`rules_elixir` 1.1.0 (released in 2024 by the RabbitMQ team) does not work
as published with Bazel 9.4 and Elixir 1.20. Three problems, three fixes:

1. Empty glob. `elixir_app` globs `LICENSE*` without `allow_empty`, and
   Bazel 8 and later reject empty globs by default:

   ```
   Error in glob: glob pattern 'LICENSE*' didn't match anything, but allow_empty is set to False
   ```

   Fix: `common --noincompatible_disallow_empty_glob` in `.bazelrc`.

2. Old Go rules. `rules_erlang` 3.16.0 asks for `rules_go` 0.41.0 and
   `gazelle` 0.33.0, and `rules_go` 0.41.0 no longer loads on Bazel 9:

   ```
   ERROR: .../external/rules_go+/go/private/rules/cgo.bzl:101:12: The CcInfo symbol has been removed, add the following to your BUILD/bzl file:
   load("@rules_cc//cc/common:cc_info.bzl", "CcInfo")
   ERROR: ... invalid registered toolchain '@go_toolchains//:all': ... compilation of module 'go/private/rules/cgo.bzl' failed
   ```

   Fix: `MODULE.bazel` asks for `rules_go` 0.66.0 and `gazelle` 0.55.0, so
   Bazel picks those instead. Nothing here uses Go; the toolchain is only
   registered.

3. New ExUnit summary. `ex_unit_test` decides pass or fail by grepping the
   last 4 lines of output for `0 failure` and `N test`. Elixir 1.20 prints
   `Result: 1 passed` instead of `1 test, 0 failures`, so a passing test was
   reported as `FAILED` even though ExUnit said all passed.

   Fix: `patches/rules_elixir_ex_unit_summary.patch`, applied with
   `single_version_override` in `MODULE.bazel`. It changes two `grep`
   patterns to also accept the new all-passed line. Failing tests still fail
   (elixir exits non-zero under `pipefail`, and `Result: 0/1 passed` does not
   match the new pattern); this was checked.

Bazel also warns that `rules_elixir`'s test rule depends on
`@bazel_tools//src/conditions:host_windows_x64_constraint`, which "will be
removed in the future". A later Bazel release is likely to break it again.

## Known limits

- Tied to this server. `MODULE.bazel` has the Rust toolchain's absolute path,
  and Erlang and Elixir are found on `PATH` when Bazel starts, so run
  `source /data/dev/env.sh` first. Another machine needs the same paths or an
  edited `MODULE.bazel`.
- `rules_elixir` looks unmaintained: one release on the registry, a patch
  needed for current Elixir, and a Bazel deprecation pending. PumpDesk would
  own a fork or carry patches.
- Elixir compiles with plain `elixirc`, outside Mix. Protocol consolidation,
  `config/*.exs`, Hex dependencies and releases are not covered.
- `MODULE.bazel.lock` is not kept (it is about 75 KB for this small module).
  `.bazelrc` sets `--lockfile_mode=off`, so Bazel does not write it. (A nested `.gitignore` is not used because the repository's ownership rules give `.gitignore` files to another seat.)
- Linux x86_64 only (the Rust toolchain is declared for that platform only).

## Next steps for 2.0

1. Hermetic toolchains (P2-BLD-03): switch Rust to `rules_rust`'s own
   `rust.toolchain(versions = ["1.100.1"])`, and Erlang/Elixir to
   `rules_erlang`'s and `rules_elixir`'s built-from-source toolchains (or a
   prebuilt OTP archive), then prove it on a clean CI runner.
2. Decide the Elixir route by measurement (RK-06): try the second option from
   RESEARCH.md R3.2, a small Bazel rule that runs `mix compile`, `mix test`
   and `mix release` with pinned Hex dependencies from `mix.lock`, on a real
   Phoenix skeleton, and compare it with patched `rules_elixir`.
3. Add a Rust crate with a crates.io dependency through `crate_universe`
   and a `Cargo.lock`, and call Rust from Elixir (Port first, NIF only on a
   dirty scheduler, per RESEARCH.md R4).
4. Add `rules_python` reading `uv.lock` (P2-BLD-02) so the current desk's
   tests run under the same `bazel test //...`.
5. Record the choice in an ADR under `docs/adr/` and keep the lock file
   (`MODULE.bazel.lock`) once the module graph is settled.

## Files

```
.bazelrc / .bazelversion
MODULE.bazel                           modules, local Rust toolchain, rules_elixir patch
BUILD.bazel                            empty root package
toolchains/local_rust.BUILD.bazel      BUILD file laid over the host Rust install
patches/rules_elixir_ex_unit_summary.patch
rust/hello/                            rust_library + rust_test
elixir/hello/                          elixir_app + ex_unit_test
```
