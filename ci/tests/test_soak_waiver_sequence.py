"""Phase 19 sequencing guard: nightly soak job stays present; waiver removal waits for 19-08.

D19-1: the 19-03 nightly soak job runs now, then rides nightly CI. This module pins
that wiring present in `.github/workflows/ci.yml` so no later wave can silently
drop it (OBS-06, criterion 6).

D19-2: PRC-08 waiver removal lands only in human-gated 19-08 as the last wave,
after the 19-03 soak receipt, with `ci/tests` green. This module does not perform
that removal; it asserts the ordering rule that the waiver set pinned in
`ci/tests/test_no_pr_waivers.py` and the one-time waiver condition in
`.github/workflows/gates.yml` move together, both sides in 19-08 (criterion 7).

All checks read workflow/test text only; nothing here edits a workflow or a waiver.

    uv run pytest -q ci/tests/test_soak_waiver_sequence.py
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CI_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "ci.yml"
GATES_WORKFLOW = REPO_ROOT / ".github" / "workflows" / "gates.yml"
WAIVERS_TEST = REPO_ROOT / "ci" / "tests" / "test_no_pr_waivers.py"
SOAK_TEST = REPO_ROOT / "tests" / "soak" / "test_soak_event_mode.py"

_WAIVERS_TUPLE = re.compile(
    r"PR_NUMBER_WAIVERS\s*:\s*tuple\[int,\s*\.\.\.\]\s*=\s*\((?P<body>[^)]*)\)"
)
_SOAK_JOB = re.compile(r"(?m)^  soak:\s*$")


def _read(path: Path) -> str:
    assert path.is_file(), f"expected file missing: {path}"
    text = path.read_text(encoding="utf-8")
    assert text.strip(), f"expected file is empty: {path}"
    return text


def test_nightly_soak_job_present_and_schedule_gated() -> None:
    text = _read(CI_WORKFLOW)
    assert _SOAK_JOB.search(text) is not None, "ci.yml has no `soak:` job"
    assert "github.event_name == 'schedule'" in text, "ci.yml soak job is not schedule-gated"


def test_nightly_soak_job_runs_slow_suite_with_required_fixture() -> None:
    text = _read(CI_WORKFLOW)
    assert 'PUMPGROK_REQUIRE_SOAK: "1"' in text, (
        "ci.yml soak job does not set PUMPGROK_REQUIRE_SOAK"
    )
    assert "uv run pytest -q -m slow tests/soak" in text, (
        "ci.yml soak job does not run the slow soak suite"
    )


def test_soak_test_stays_slow_and_skip_guarded() -> None:
    text = _read(SOAK_TEST)
    assert "@pytest.mark.slow" in text, "soak test lost its slow marker"
    assert "PUMPGROK_REQUIRE_SOAK" in text, "soak test lost its skip guard env"
    assert "pytest.skip" in text, "soak test lost its skip guard"


def _waiver_numbers() -> tuple[int, ...]:
    """Pin numbers from the PR head, never the worktree file.

    gate-self-test overlays ci/tests/ from the base ref, so reading the
    worktree file would test the base pin against the PR gates.yml -- a mix
    whose sides can never move together. ``git show HEAD:`` resolves the file
    the change under test actually carries (on main, HEAD is main itself).
    """
    rel = WAIVERS_TEST.relative_to(REPO_ROOT).as_posix()
    try:
        out = subprocess.run(
            ["git", "show", f"HEAD:{rel}"],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
            check=True,
        ).stdout
    except subprocess.CalledProcessError as exc:
        raise AssertionError(f"cannot read HEAD:{rel}; gate needs a git checkout") from exc
    match = _WAIVERS_TUPLE.search(out)
    assert match is not None, (
        "PR_NUMBER_WAIVERS tuple not found in HEAD:ci/tests/test_no_pr_waivers.py; "
        "the ordering guard cannot verify waiver state"
    )
    return tuple(int(n) for n in re.findall(r"\d+", match.group("body")))


def test_waiver_state_and_gates_move_together_in_19_08() -> None:
    numbers = _waiver_numbers()
    gates_text = _read(GATES_WORKFLOW)
    if numbers:
        for n in numbers:
            assert f"pull_request']['number'] != {n}" in gates_text, (
                f"waiver {n} is pinned in test_no_pr_waivers.py but gates.yml "
                "no longer carries its one-time waiver condition; both sides "
                "of the removal move together in 19-08"
            )
    else:
        assert "pull_request']['number'] != " not in gates_text, (
            "waiver set is empty but gates.yml still carries a one-time "
            "PR-number waiver condition; both sides of the removal move "
            "together in 19-08"
        )
