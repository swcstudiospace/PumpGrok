# Phase 19-07 Summary: milestone audit with per-requirement evidence (OBS-05)

Scope: 19-07 PLAN (wave 4, bot-00-chief), criteria 8, 5 and 10. Branch
`bot-00-chief/phase-19-audit` from main `7094a60c`; audit commit `b826c3d9`,
rebased by orchestrator to `8050e22b`. Audit-only: no code, workflow, `ci/**`,
docs, `contracts/**` or CHANGELOG change on this branch.

## Outcome

`.planning/milestones/v4-MILESTONE-AUDIT.md` completed:

- One row per REQUIREMENTS id, 191/191, each naming concrete evidence (requirement
  Check command + merged-commit / human-approved receipt pointer for 19-01..19-06
  lanes: 19-01 `4d203584`, 19-02 `fa44c49b`, 19-03 `9c282f94`, 19-04
  `d590db8e/860296b9/cd4242be/54207bf3/7094a60c`, 19-05 `e821693c`, 19-06
  `a188dfc0`, HOST-06 follow-up `9c617071`).
- Criteria 8, 5 and 10 quoted verbatim from ROADMAP.md with observed receipts.
- Docs rows (OBS-04) traced to the 19-04 lane; live-exit-3 proof row recorded
  (T2) with the exact orchestrator command, `tests/safety` pointer and observed
  exit-3 output (8 of 9 preconditions unmet; only the notional-cap row met).
- G1/G2/G3 closed-or-carried: carried as PENDING/BLOCKED with HITL refs, never
  passed (fail-closed).

## Verification evidence (exit codes observed)

Run by P19Exec07 on the `7094a60c` worktree (pre- and post-commit), plus the
orchestrator's re-verification on rebased tip `8050e22b` (worktree /tmp/tmav):

- Criterion 8 loop
  (`for r in $(grep -oE '^- \[.\] [A-Z]+-[0-9]+' .planning/REQUIREMENTS.md | grep -oE '[A-Z]+-[0-9]+'); do grep -q $r .planning/milestones/v4-MILESTONE-AUDIT.md || exit 1; done`):
  exit 0, 0 missing — both on the worktree and, as reported by the orchestrator,
  on tip `8050e22b`.
- `./scripts/verify_doc_commands.sh`: exit 0 (`pass=2 skip=9 fail=0`).
- `./scripts/check.sh`: exit 0 (35 skills, 10 agents, 640 markdown files).
- `uv run pytest -q tests/test_skill_manifests.py`: exit 0 (148 passed).
- `grep -qE 'event mode|wake_mode' README.md SETUP.md CLAUDE.md`: exit 0.
- `uv run pytest -q tests/safety`: exit 0 (290 passed).
- `uv run pumpgrok run --mode live --once; test $? -eq 3`: exit 0 (live exits 3)
  — observed on the worktree and confirmed by the orchestrator on tip `8050e22b`
  (audit file is the only diff vs main).
- G-2 receipt: `.receipts/bot-00-chief/v4-p19-07-audit.json` (this plan's
  commands + exit codes + orchestrator tip results).

## Deferred / blocked items (explicit, not complete)

- G1 — Phase 18 amendment-wait plans 18-03/04/05/06/08/09 UNMERGED (merge only
  after owner-approved 18-07 PR, HUMAN GATE). 21 requirements PENDING/BLOCKED
  (RSK-04/06/09, LIV-03..20, PRC-07) + 13 Phase 17 Partial remainders
  (RSK-01/02/03/05/08, PRM-01..06, RT-03/04). 18-10 executing, 18-11 planned.
- G2 — PRC-08 BLOCKED on human-gated 19-08 (`bot-02-risk/phase-19-waiver-removal`,
  merges last after owner approval; 19-06 sequence guard merged).
- G3 — PRC-06 PENDING on journal-owned 19-09 (`bot-09-journal/phase-19-changelog`;
  hash literal subject to owner confirmation D19-4; no Phase 18 lines exist yet).
- Paper-only invariant holds throughout: live exit 3 observed on the audited tree;
  no agent arms, extends or widens an arm record.
