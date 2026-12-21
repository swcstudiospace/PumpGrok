# Non-functional requirements - PumpGrok outstanding milestones (T1482-req)

> Status: historical record from November 2026. It describes the desk as it was then, under the project's former name PumpGrok. For the current desk see [README.md](../../README.md) and [docs/ROADMAP.md](../ROADMAP.md).

Each NFR states a measurable target and the owner of its check.
Targets reject vague adjectives; every target carries a number and a unit.

## NFR-P1 performance

Replay smoke completes 1 full ten-seat cycle in 60 seconds or less on the CI runner; the full root test suite completes in 900 seconds or less. Verified by A08 using the replay-smoke and pytest-suite checks with wall-clock timings recorded per run.

## NFR-S1 security

The secret scanner reports 0 secret shapes over committed files and the desk integrity gate reports 0 live-write tools across 10 rosters, with 0 registered live adapters at startup. Verified by A10 using the secret-scan and adapter-scan checks plus gate G-3 and G-7.

## NFR-A1 accessibility

Every CLI error emits 1 single-line ASCII record carrying an exit code, and every operator document passes the ASCII lint with 0 non-ASCII bytes. Verified by A08 using the check-sh check and exit-code assertions on 6 error paths.

## NFR-I1 internationalisation

Dates and times serialize in ISO 8601 UTC with 0 locale-dependent formats, and all 10 seat names are ASCII identifiers. Verified by A08 using a format scan over 0 locale-sensitive calls and a roster name check.

## NFR-C1 compliance

Zero fund-moving code paths ship: live mode exits 3, 0 keys exist in the repository, and 0 manipulation tools register; engagement levels stay within research and paper for 100 percent of roster entries. Verified by A10 using the live-refusal, secret-scan and adapter-scan checks.
