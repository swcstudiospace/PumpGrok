## What changed

<!-- One change unit, from a bot-0N-<seat>/<unit> branch. Summarise the diff. -->

## What deliberately did not change

<!-- Scope you considered and left alone, and why. -->

## Ownership

<!-- Acting seat (from the branch prefix) and the ownership.yaml patterns that cover every path in this PR. Cross-seat work: name the integrating seat and link the coordination issue. -->

## Verification

<!-- The receipt for this change lives at .receipts/<seat>/v4-p*.json (force-added).
     List the commands run and their exit codes, mirroring the receipt. -->

- [ ] `./scripts/check.sh` exits 0
- [ ] `python3 ci/gates/run_all.py --bot <seat> --base origin/main --receipt <receipt> --strict` exits 0
- [ ] Canonical suite (`make check`) or CI green

## Safety

- [ ] No code path that moves real funds; research/paper levels only
- [ ] No secrets, keys or `.env` contents in the diff
- [ ] No return claims in code, docs or copy
