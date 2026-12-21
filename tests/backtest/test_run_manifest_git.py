"""BT-01 edges: manifest validation, dataset digest refusals and the code-version lookup.

The code version is read from git's own files, never by running git. These tests build
synthetic git directories under tmp_path (plain checkouts, worktree gitfiles, loose refs,
packed-refs, detached HEAD) and check every fallback to UNKNOWN-DEV. Nothing here touches
the real checkout.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from pumpgrok.backtest import manifest
from pumpgrok.backtest.manifest import (
    RUN_ID_VERSION,
    UNKNOWN_DEV,
    RunManifest,
    build_manifest,
    dataset_digest,
    default_code_version,
)

SHA_A = "a" * 40
SHA_B = "b" * 40
HEX64 = "0" * 64


def _manifest_fields(**overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "run_id_version": RUN_ID_VERSION,
        "dataset": "smoke",
        "dataset_digest": HEX64,
        "seed": 1,
        "filter_settings_hash": HEX64,
        "param_set_hash": HEX64,
        "code_version": "TEST",
        "run_id": HEX64,
    }
    fields.update(overrides)
    return fields


# --------------------------------------------------------------------------- RunManifest


def test_manifest_accepts_well_formed_fields() -> None:
    assert RunManifest(**_manifest_fields()).seed == 1


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("run_id_version", "2"),
        ("dataset_digest", "A" * 64),
        ("filter_settings_hash", "0" * 63),
        ("param_set_hash", "g" * 64),
        ("run_id", ""),
    ],
)
def test_manifest_refuses_malformed_fields(field: str, value: object) -> None:
    with pytest.raises(ValidationError) as excinfo:
        RunManifest(**_manifest_fields(**{field: value}))
    assert field in str(excinfo.value)


@pytest.mark.parametrize("flag", [True, False])
def test_manifest_refuses_a_bool_seed(flag: bool) -> None:
    # Regression: the check ran after int coercion, so True arrived as 1 and was accepted.
    with pytest.raises(ValidationError, match="not a bool"):
        RunManifest(**_manifest_fields(seed=flag))


@pytest.mark.parametrize("seed", [0, 1, 20260101, -5])
def test_manifest_accepts_any_int_seed(seed: int) -> None:
    assert RunManifest(**_manifest_fields(seed=seed)).seed == seed


# --------------------------------------------------------------------------- dataset_digest


def test_dataset_digest_refuses_a_missing_directory(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        dataset_digest(tmp_path / "absent")


def test_dataset_digest_refuses_an_empty_directory(tmp_path: Path) -> None:
    # A sub-directory is not a file, so it does not count as dataset content.
    (tmp_path / "nested").mkdir()
    with pytest.raises(ValueError, match="no files"):
        dataset_digest(tmp_path)


def test_build_manifest_refuses_an_empty_dataset_name() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        build_manifest("", 1, HEX64, HEX64, "TEST")


# --------------------------------------------------------------------------- _git_dir


def test_git_dir_finds_a_plain_checkout_from_a_nested_path(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    nested = tmp_path / "src" / "pkg"
    nested.mkdir(parents=True)
    assert manifest._git_dir(nested) == tmp_path / ".git"


def test_git_dir_follows_a_worktree_gitfile(tmp_path: Path) -> None:
    real = tmp_path / "main" / ".git" / "worktrees" / "wt"
    real.mkdir(parents=True)
    worktree = tmp_path / "wt"
    worktree.mkdir()
    (worktree / ".git").write_text("gitdir: ../main/.git/worktrees/wt\n", encoding="utf-8")
    assert manifest._git_dir(worktree) == real.resolve()


@pytest.mark.parametrize(
    "content",
    [
        b"not a gitfile\n",
        b"gitdir: ../nowhere\n",
        b"\xff\xfe\x00 not utf-8",
    ],
    ids=["no-gitdir-prefix", "target-missing", "undecodable"],
)
def test_git_dir_refuses_a_bad_gitfile(tmp_path: Path, content: bytes) -> None:
    worktree = tmp_path / "wt"
    worktree.mkdir()
    (worktree / ".git").write_bytes(content)
    assert manifest._git_dir(worktree) is None


# --------------------------------------------------------------------------- _read_ref


def _gitdir(tmp_path: Path) -> Path:
    gitdir = tmp_path / ".git"
    gitdir.mkdir()
    return gitdir


def test_read_ref_prefers_a_loose_ref(tmp_path: Path) -> None:
    gitdir = _gitdir(tmp_path)
    (gitdir / "refs" / "heads").mkdir(parents=True)
    (gitdir / "refs" / "heads" / "main").write_text(SHA_A + "\n", encoding="utf-8")
    (gitdir / "packed-refs").write_text(f"{SHA_B} refs/heads/main\n", encoding="utf-8")
    assert manifest._read_ref(gitdir, gitdir, "refs/heads/main") == SHA_A


def test_read_ref_falls_back_to_packed_refs(tmp_path: Path) -> None:
    gitdir = _gitdir(tmp_path)
    (gitdir / "refs" / "heads").mkdir(parents=True)
    # A loose ref that is not a sha is ignored, not trusted.
    (gitdir / "refs" / "heads" / "main").write_text("garbage\n", encoding="utf-8")
    (gitdir / "packed-refs").write_text(
        "# pack-refs with: peeled fully-peeled sorted\n"
        f"{SHA_A} refs/heads/other\n"
        f"^{SHA_A}\n"
        "malformed-line-without-space\n"
        f"{SHA_B} refs/heads/main\n",
        encoding="utf-8",
    )
    assert manifest._read_ref(gitdir, gitdir, "refs/heads/main") == SHA_B


def test_read_ref_reads_packed_refs_from_the_common_dir(tmp_path: Path) -> None:
    gitdir = _gitdir(tmp_path)
    common = tmp_path / "common"
    common.mkdir()
    (common / "packed-refs").write_text(f"{SHA_B} refs/heads/main\n", encoding="utf-8")
    assert manifest._read_ref(gitdir, common, "refs/heads/main") == SHA_B


def test_read_ref_refuses_a_packed_entry_that_is_not_a_sha(tmp_path: Path) -> None:
    gitdir = _gitdir(tmp_path)
    (gitdir / "packed-refs").write_text("nothex refs/heads/main\n", encoding="utf-8")
    assert manifest._read_ref(gitdir, gitdir, "refs/heads/main") is None


def test_read_ref_returns_none_for_an_unknown_ref(tmp_path: Path) -> None:
    assert manifest._read_ref(_gitdir(tmp_path), tmp_path / "absent", "refs/heads/x") is None


# --------------------------------------------------------------------------- default_code_version


def _use_gitdir(monkeypatch: pytest.MonkeyPatch, gitdir: Path | None) -> None:
    monkeypatch.setattr(manifest, "_git_dir", lambda _start: gitdir)


def test_code_version_is_unknown_off_git(monkeypatch: pytest.MonkeyPatch) -> None:
    _use_gitdir(monkeypatch, None)
    assert default_code_version() == UNKNOWN_DEV


def test_code_version_is_unknown_without_head(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _use_gitdir(monkeypatch, _gitdir(tmp_path))
    assert default_code_version() == UNKNOWN_DEV


def test_code_version_reads_a_detached_head(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gitdir = _gitdir(tmp_path)
    (gitdir / "HEAD").write_text(SHA_A + "\n", encoding="utf-8")
    _use_gitdir(monkeypatch, gitdir)
    assert default_code_version() == SHA_A


def test_code_version_refuses_a_malformed_head(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gitdir = _gitdir(tmp_path)
    (gitdir / "HEAD").write_text("not-a-sha\n", encoding="utf-8")
    _use_gitdir(monkeypatch, gitdir)
    assert default_code_version() == UNKNOWN_DEV


def test_code_version_resolves_a_branch_through_the_common_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A linked worktree: HEAD lives in its own git dir, the branch in the shared one.
    common = tmp_path / "main.git"
    gitdir = common / "worktrees" / "wt"
    gitdir.mkdir(parents=True)
    (gitdir / "commondir").write_text("../..\n", encoding="utf-8")
    (gitdir / "HEAD").write_text("ref: refs/heads/feature\n", encoding="utf-8")
    (common / "packed-refs").write_text(f"{SHA_B} refs/heads/feature\n", encoding="utf-8")
    _use_gitdir(monkeypatch, gitdir)
    assert default_code_version() == SHA_B


def test_code_version_ignores_a_commondir_that_points_nowhere(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gitdir = _gitdir(tmp_path)
    (gitdir / "commondir").write_text("../missing\n", encoding="utf-8")
    (gitdir / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (gitdir / "packed-refs").write_text(f"{SHA_A} refs/heads/main\n", encoding="utf-8")
    _use_gitdir(monkeypatch, gitdir)
    assert default_code_version() == SHA_A


def test_code_version_is_unknown_for_an_unresolved_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gitdir = _gitdir(tmp_path)
    (gitdir / "HEAD").write_text("ref: refs/heads/unborn\n", encoding="utf-8")
    _use_gitdir(monkeypatch, gitdir)
    assert default_code_version() == UNKNOWN_DEV
