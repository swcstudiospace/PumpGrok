"""The signer's secret loader: the process environment wins; bad files refuse."""

from __future__ import annotations

from pathlib import Path

import pytest

from desk_signer.secret_env import load_secret_env
from desk_signer.server import SignerConfigError


def test_values_load_without_overriding_the_environment(tmp_path: Path) -> None:
    (tmp_path / "scope").write_text("# c\nA='one'\nB=two\n", encoding="utf-8")
    environ = {"B": "kept"}
    load_secret_env("scope", directory=tmp_path, environ=environ)
    load_secret_env("absent", directory=tmp_path, environ=environ)
    assert environ == {"A": "one", "B": "kept"}


def test_a_malformed_line_refuses_without_echoing_it(tmp_path: Path) -> None:
    (tmp_path / "scope").write_text("sekret-value\n", encoding="utf-8")
    with pytest.raises(SignerConfigError) as refusal:
        load_secret_env("scope", directory=tmp_path, environ={})
    assert "line 1" in str(refusal.value)
    assert "sekret-value" not in str(refusal.value)
