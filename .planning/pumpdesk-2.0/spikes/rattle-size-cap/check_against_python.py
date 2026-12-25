"""Cross-checks the Rattle size cap against the desk's Python rule.

1. The spec's rounding: for every equity in 0..2**64-1, floor(equity * 200 / 10000) (specs/Lib.antt)
   should equal the desk's int(Decimal("0.02") * equity) (src/pumpgrok/risk/engine/steps.py:442).
   This samples edges and random values; it is a test, not a proof.
2. The demo's rows: reads the output of demo/main.rt on standard input, if any, and recomputes each
   row with the desk's rule (steps.py:437-446).

Usage: python3 -I check_against_python.py [< demo-output.txt]
"""

import random
import re
import sys
from decimal import Decimal

U64_MAX = 2**64 - 1
FRACTION = Decimal("0.02")  # risk.max_trade_fraction in every config overlay


def desk_cap(equity: int) -> int:
    # steps.py:442: cap = int(self._budget.max_trade_fraction * ctx.equity)
    return int(FRACTION * equity)


def desk_rule(requested: int, equity: int) -> tuple[int, bool]:
    # steps.py:443-446: capped, not rejected
    cap = desk_cap(equity)
    if requested > cap:
        return cap, True
    return requested, False


def spec_cap(equity: int) -> int:
    return equity * 200 // 10000


def check_rounding(samples: int = 200_000) -> int:
    rng = random.Random(272)  # noqa: S311  (seeded test sampling, not cryptography)
    values = list(range(0, 20_001)) + [U64_MAX - k for k in range(0, 20_001)]
    values += [10**k + d for k in range(0, 20) for d in (-1, 0, 1) if 0 <= 10**k + d <= U64_MAX]
    values += [rng.randrange(0, U64_MAX + 1) for _ in range(samples)]
    bad = [e for e in values if spec_cap(e) != desk_cap(e)]
    print(f"rounding: {len(values)} equities checked, {len(bad)} differ")
    for e in bad[:5]:
        print(f"  equity={e} spec={spec_cap(e)} desk={desk_cap(e)}")
    return len(bad)


ROW = re.compile(
    r"requested=\s*(\d+)\s+equity=\s*(\d+)\s+cap=\s*(\d+)\s+->\s+size=\s*(\d+)\s+capped=(true|false)"
)


def check_demo(text: str) -> int:
    rows = bad = 0
    for line in text.splitlines():
        m = ROW.search(line)
        if not m:
            continue
        rows += 1
        requested, equity, cap, size = (int(m.group(i)) for i in range(1, 5))
        capped = m.group(5) == "true"
        want = desk_rule(requested, equity)
        if (size, capped) != want or cap != desk_cap(equity):
            bad += 1
            print(f"  MISMATCH {line.strip()} desk={want} desk_cap={desk_cap(equity)}")
    print(f"demo rows: {rows} checked against the desk rule, {bad} differ")
    return bad


def main() -> int:
    failures = check_rounding()
    if not sys.stdin.isatty():
        failures += check_demo(sys.stdin.read())
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
