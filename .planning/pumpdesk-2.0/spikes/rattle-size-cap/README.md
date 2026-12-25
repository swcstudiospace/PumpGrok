# Spike: the per-trade size cap in Rattle, with a proof

Issue #272. A first look at a verified core for PumpDesk 2.0 (see `../../ROADMAP.md`, phase 2.0-P2).
This is a spike: nothing here is wired into the desk, and nothing in the desk changes.

**Result in one line.** The Rattle compiler proved all five contracts of the size cap, plus no
overflow, no panic and termination, for every pair of 64-bit inputs, with no proof written by hand.
It refused three broken versions (a 3 percent cap, a reject instead of a cap, and an overflowing
formula) and printed a counterexample for each. It did **not** produce a *verdict* (a theorem about
a whole program's machine code). Why, and what that leaves open, is below.

## What is here

| Path | What it is |
|---|---|
| `src/lib.rt` | The Rattle code: `trade_cap` and `cap_trade_size`, with their contracts |
| `specs/Lib.antt` | The spec the contracts use: `trade_cap equity = equity * 200 / 10000` over natural numbers |
| `proofs/Lib.antt` | One line: the library's default tactic (`auto`) answers every goal |
| `negative/*.rt` | Three **deliberately wrong** copies of `src/lib.rt`, each with one bug. They must be refused. No build includes them |
| `demo/main.rt` | A small program that prints the cap on nine cases. Built **without** proofs (it prints) |
| `check_against_python.py` | Compares the spec's rounding and the demo's rows with the desk's Python rule |
| `prove.sh` | Runs everything below from scratch and fails if any result differs |

## The rule it matches

The current desk (Python), `src/pumpgrok/risk/engine/steps.py` lines 437 to 446:

```python
def _step_max_trade_fraction(self, ctx: _StepCtx) -> None:
    ctx.mark("max_trade_fraction")
    if not ctx.is_buy:
        return
    assert ctx.final_size is not None
    cap = int(self._budget.max_trade_fraction * ctx.equity)
    if ctx.final_size > cap:
        ctx.final_size = cap
        ctx.capped = True
        ctx.caps["max_trade_fraction"] = cap
```

- The fraction is `Decimal("0.02")` (`src/pumpgrok/core/risk_budget.py:41`, `max_trade_fraction = "0.02"`
  in all four `src/pumpgrok/config/overlays/*.toml`).
- "Size above this is capped, not rejected, and the decision says so" (`docs/RISK_POLICY.md:48`); the
  breach table (`docs/RISK_POLICY.md:89`) says the order proceeds with `capped = true`.
- Units: `ctx.equity` and `ctx.final_size` are whole lamports (`int`). The request is the order's
  `size_lamports` (`src/pumpgrok/risk/engine/core.py:490`), which must be above 0
  (`src/pumpgrok/core/adapter.py:44`).
- Rounding: `Decimal * int` is exact here and `int()` truncates toward zero, so for equity ≥ 0 the cap
  is floor(equity × 0.02) = floor(equity × 200 / 10000) lamports.

How the Rattle version maps onto it:

| Python (steps.py) | Rattle (`src/lib.rt`) | Notes |
|---|---|---|
| `int(Decimal("0.02") * equity)`, line 442 | `trade_cap(equity_lamports: u64) -> u64` | Same value for every u64 equity: `check_against_python.py` compares the two on 240,062 equities (all of 0..20,000, the top 20,001 u64 values, powers of ten, 200,000 random), 0 differ. A test, not a proof |
| `if final_size > cap: final_size = cap`, lines 443 to 444 | `cap_trade_size(requested, equity) -> (u64, bool)`, size | Strict `>`: a request exactly at the cap passes unchanged, as in Python |
| `ctx.capped = True`, line 445 | the `bool` in the result | `false` when not capped |
| `if not ctx.is_buy: return`, line 439 | not modelled | The caller calls it for buys only |
| equity is a Python `int`, possibly negative | `u64`, never negative | See "Edge cases" |
| the fraction comes from config (0 to 1) | fixed at 200 basis points | See "Not proved" |

### Edge cases

- **Zero equity**: the cap is 0, so any request comes back as `(0, true)`, as in Python (cap 0, capped).
  In both, the later `size_too_small` step (`steps.py:542-548`) then rejects the order.
- **Negative equity** cannot be passed to a `u64`. In Python, `int()` truncates toward zero, so equity
  −149 gives cap −2 and a negative `final_size`, which `size_too_small` then rejects. A Rattle caller
  would clamp negative equity to 0 first, giving size 0, which `size_too_small` also rejects. The end
  result (no trade) is the same, but the intermediate value differs; this is a deliberate choice of
  the spike, not something the compiler checked.
- **Small equity** rounds down: 149 lamports gives a cap of 2; under 50 lamports gives 0.
- **Overflow**: `equity * 200` overflows a u64 above about 9.2 × 10^16 lamports (about 92 million SOL).
  `trade_cap` computes `(equity / 10000) * 200 + (equity % 10000) * 200 / 10000`, which never
  overflows and equals floor(equity × 200 / 10000) exactly; the compiler proved both facts (and
  refused the plain `equity * 200 / 10000`, see `negative/naive_overflow.rt`).
- **Zero request** is allowed in Rattle (returns `(0, false)`); Python's order model refuses it earlier.

## The contracts

```rattle
#[total]
pub fn trade_cap(equity_lamports: u64) -> u64
    ensures { result ≡ specs.trade_cap equity_lamports }

#[total]
pub fn cap_trade_size(requested_lamports: u64, equity_lamports: u64) -> (u64, bool)
    ensures never_above_cap { result.0 ≤ specs.trade_cap equity_lamports }
    ensures never_above_request { result.0 ≤ requested_lamports }
    ensures within_cap_unchanged {
        requested_lamports ≤ specs.trade_cap equity_lamports →
            (result.0 ≡ requested_lamports) × (result.1 ≡ false)
    }
    ensures over_cap_is_capped {
        specs.trade_cap equity_lamports < requested_lamports →
            (result.0 ≡ specs.trade_cap equity_lamports) × (result.1 ≡ true)
    }
    ensures zero_equity { equity_lamports ≡ 0 → result.0 ≡ 0 }
```

In plain English: the size never exceeds 2 percent of equity (rounded down to a whole lamport, as
the desk rounds) and never exceeds the request; a request within the cap comes back unchanged and
not flagged; a request over the cap comes back at exactly the cap and flagged (capped, not
rejected); zero equity gives size 0. Results are non-negative because a `u64` is a natural number in
the logic. There is no `requires`, so all of this holds for every pair of u64 inputs.

`#[total]` adds that each function never panics and always returns. In Rattle, `+`, `*`, `/` and `%`
are not checked at run time: each one is a proof obligation (no overflow, no division by zero).

## What the compiler proved

The theorem step on `src/lib.rt` exits 0 and writes a theorem. A passing step prints nothing about
its proofs; the evidence is the exit status, the theorem file, and that the same step refuses each
broken version below. `--trial` (which reports any unproved goal) also printed nothing. The same
crate also passed the steps that Rattle's Bazel rules run for a shared library: `contracts`, then
`theorem` against its own contracts, then `typing`.

```
== proving src/lib.rt
   PASS: theorem written, every goal proved (19 s)

== proving src/lib.rt as a library (contracts, theorem, typing)
   PASS: contracts, theorem and typing
```

The broken versions, each a one-line change to `src/lib.rt`, and the compiler's output (trimmed;
`prove.sh` keeps the full logs):

**`negative/three_percent.rt`** computes the cap with 300 basis points.

```
error: `trade_cap` has goals that its tactic doesn't prove
    goal returns, line 35 : ⟦result ≡ specs.trade_cap equity_lamports⟧ where equity_lamports = args.equity_lamports, result = (blocks.result * 300) + ((rest.result * 300) / 10000)
      -- change the statement, or bring in a hypothesis that rules out the values shown — `grind_qf`: the goal does not follow.
      -- `known.rest.result` = `34`, `known.args.equity_lamports` = `34`, `known.blocks.result` = `0`, ...
found 1 error
```

The counterexample: with equity 34 lamports, 3 percent rounds to 1 but 2 percent rounds to 0.

**`negative/reject_over_cap.rt`** returns `(0, true)` for an over-size buy (a reject, not a cap).

```
error: `cap_trade_size` has goals that its tactic doesn't prove
    goal returns-clause-over_cap_is_capped, line 59 : ⟦specs.trade_cap equity_lamports < requested_lamports → (result.0 ≡ specs.trade_cap equity_lamports) × (result.1 ≡ true)⟧ ...
      -- at ... `known.args.equity_lamports` = `50`, `known.if-requested_lamports-cap.value.0` = `0`
      -- `known.args.requested_lamports` = `2`, `known.trade_cap-cap.result` = `1`, ...
found 1 error
```

The counterexample: equity 50 (cap 1), request 2: the size should be 1, the broken code gives 0.

**`negative/naive_overflow.rt`** computes `equity_lamports * 200 / 10000` directly.

```
error: `trade_cap` has goals that its tactic doesn't prove
    goal overflow_mul-result, line 34 : (args.equity_lamports * 200) < (2 ^ 64)
      -- at `known.args.equity_lamports` = `92233720368547759`
found 1 error
```

The counterexample: the smallest equity whose `* 200` overflows a u64.

`prove.sh` checks that each refusal happens at exactly that goal, not for some other reason.

## What it did not prove

- **No verdict.** A Rattle verdict is the theorem about a whole program, down to its x86 machine code,
  and it links the theorems of every crate below, including the standard library's `core`. This spike
  proved the size cap's own theorem against `core`'s *contracts*, but did not prove `core` itself (its
  theorem) and has no proved program (`main`), so no verdict exists. Phase 2.0-P2's exit criterion 1
  asks for one.
- **The demo is unproved.** `demo/main.rt` prints, so it is built with `rattle build --unproved`, and
  the compiler says so: "this build checks no proof, so no theorem covers it". It is a check by eye.
- **That the spec is the desk's rule.** `specs/Lib.antt` was written by hand to match `steps.py:442`.
  The match is tested (240,062 equities and 9 demo rows, 0 differ), not proved.
- **The configurable fraction.** The desk reads the fraction from config (`ge=0, le=1`); the spike
  fixes 0.02. A general version needs `requires { bps ≤ 10000 }` and nonlinear arithmetic, which the
  default tactic may not do alone.
- **Negative equity, sells, and the other caps** (`max_token_fraction`, the strategy slice) are out of scope.
- **The source-to-MIR step is trusted.** Rattle proves contracts against its MIR (an intermediate
  form); its frontend from source to MIR has no defined semantics and is trusted (Rattle's README and
  `rattle/docs/THREAT_MODEL.md`).
- **Speed.** Nothing here measures the speed of the generated code.

## Commands

Everything runs on the Forge server, outside the repository except for reading these files:

```sh
cd .planning/pumpdesk-2.0/spikes/rattle-size-cap
bash prove.sh               # about 9 minutes from scratch; exit 0 means every result above held
KEEP=1 bash prove.sh        # under 2 minutes, reusing the checked logic and core's contracts
```

`prove.sh` writes only under `$WORK` (default `/data/administrator/tmp/rattle-size-cap/work`). Its steps:

1. List the libraries of Rattle's logic (those of `//bazel:logic` in `rattle/bazel/BUILD.bazel`) and
   hash them with Rattle's `bazel/hash_library.sh`. The 37 that contracts are stated in must match the
   hashes compiled into this `rattle` (they do: "41 libraries, 37 match the compiler's own hashes, 0 differ").
2. `rattle logic --crate-name checked_logic --output $WORK/checked-logic --logic-hashes ... --logic NAME=FOLDER ...`
3. `rattle contracts --crate-name core --library-crates core --max-type-depth 2 ...` with core's `specs/`
   and `proofs/Impls*` as `--antt`, then `library/core/src/lib.rt`.
4. The proof of this crate:
   ```sh
   rattle theorem --crate-name size_cap --output $WORK/good/size_cap.theorem --threads 12 \
     --checked-logic $WORK/checked-logic --logic-hashes $WORK/logic.hashes --logic NAME=FOLDER ... \
     --interface $RATTLE/bazel-bin/library/core/core.rti \
     --codegen-interface $RATTLE/bazel-bin/library/core/core.rtc \
     --contracts $WORK/core/core.contracts \
     --antt Lib.antt=proofs/Lib.antt --spec Lib.antt=specs/Lib.antt --untracked src/lib.rt
   ```
5. The same crate as a library: `rattle contracts`, `rattle theorem --contracts size_cap.contracts`,
   `rattle typing`.
6. Step 4 on each `negative/*.rt`, which must fail at its expected goal.
7. `rattle build --unproved` of `demo/main.rt` (with the library's `.rti` files), run it, then
   `python3 -I check_against_python.py < output`.

### The compiler and QEMU

`/data/dev/rattle/bin/rattle` is a two-line wrapper: it runs `/data/dev/rattle/rattle.bin` through
`/data/dev/rattle/bin/run-x86-64-v3`. Rattle's compiler is itself a Rattle program built for
x86-64-v3, and this server's Xeon E5-2697 v2 has AVX but not AVX2, BMI or FMA, so the wrapper runs it
under `qemu-x86_64 -cpu max` (on a CPU with AVX2 it runs natively). Every step above, and the demo,
ran under that emulation. Set `RATTLE` and `RUN` to run elsewhere.

### Why not Bazel

Rattle's own route is `bazel build //PACKAGE:NAME`, with a `rattle_library` rule. Tried here first
(a small Bazel module with `local_path_override` to Rattle's checkout): analysis stopped because the
proof rules depend on AnTT's checker built from Rust source, which needs a Rust toolchain that Bazel
would download, and this spike downloads nothing. So `prove.sh` runs the same compiler steps that
Rattle's rules run (`rattle/bazel/proofs.bzl`), by hand. On a machine where Bazel can fetch its
toolchains, a `BUILD.bazel` with `rattle_library(name = "size_cap")` should be the whole build file.

### Setup that was already on Forge

- Rattle's checkout at `/data/dev/src/rattle`, at commit `3237c1496bb7566637d2bacf51c67d8c984d4e56`
  ("Initial release", 2026-12-17).
- The compiler, bootstrapped from that commit: `/data/dev/rattle/state` reads
  `DONE: 3237c1496 f33002fbf311d44a` (commit, then the first 16 hex digits of the binary's SHA-256).
- The library's interfaces in `/data/dev/src/rattle/rattle/bazel-bin/library/*/` (from
  `bazel build --output_groups=code //library/...`, which proves nothing) and
  `build/call-table/` (written by Rattle's `bootstrap.sh`).

## Time taken

Measured on Forge (2 × Xeon E5-2697 v2, under QEMU, shared with other jobs), on 2026-12-22:

| Step | Time |
|---|---|
| Check the logic (1,749 AnTT files, 24 threads) | 154 s (167 s on a first run with 32 threads) |
| core's contracts | 278 s |
| Theorem of `src/lib.rt` | 19 s |
| Library steps (contracts, theorem, typing) | about 37 s |
| Each negative example (to refusal) | 15 to 25 s |
| Unproved demo build | about 2 s |
| All of `prove.sh` from scratch | 550 s |

The spike itself, from reading the desk's rule to this README, took about 35 minutes. The
proofs needed no hand-written lemma: the first version of the contracts was proved as written.

## Limits of a research-preview compiler

Rattle's README calls it a research preview: "not maintained and not accepting contributions", "not
security audited", and "AnTT and Rattle both have known holes, and there may be more. Please do not
use either for production use cases." Its theorems end at a model of x86 and Linux whose match with
real ones is tested, not proved, and the `rattle` executable statically links AnTT and musl, so
theorems about the compiler do not strictly carry over to the binary. Here, the compiler also ran
under QEMU's emulated CPU, which is tested but not proved either. Treat a pass as strong evidence, not
a guarantee.

## Next steps

1. Get a verdict: prove `core` (its theorem step, likely long under QEMU; a machine with AVX2 avoids
   the emulation), then a small proved program that calls `cap_trade_size`.
2. Make the fraction a parameter (`requires { bps ≤ 10000 }`) and see how much proof the nonlinear
   goals need.
3. The differential test that phase 2.0-P2 asks for: at least 1,000,000 generated inputs against
   `steps.py`, through the C ABI or a pipe, not only the rounding formula.
4. Add `max_token_fraction` and the strategy slice, which reject below the minimum trade, so the
   contracts must cover both outcomes.
5. Run it under Bazel in CI once its toolchains can be fetched there (`../../ROADMAP.md`, phase 2.0-P1).
