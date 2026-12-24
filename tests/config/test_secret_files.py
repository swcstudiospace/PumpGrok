"""Docker secret files become process settings without overriding the environment."""

from __future__ import annotations

from pathlib import Path

import pytest

from pumpgrok.config.secret_files import load_secret_env
from pumpgrok.config.settings import ConfigError


def test_values_are_loaded_and_the_environment_wins(tmp_path: Path) -> None:
    (tmp_path / "scope").write_text("# comment\n\nA=from-file\nB='quoted=value'\n")
    environ = {"A": "from-env"}
    load_secret_env("scope", "absent", directory=tmp_path, environ=environ)
    assert environ == {"A": "from-env", "B": "quoted=value"}


def test_a_malformed_line_refuses_without_echoing_it(tmp_path: Path) -> None:
    (tmp_path / "scope").write_text("hunter2-value\n")
    with pytest.raises(ConfigError) as caught:
        load_secret_env("scope", directory=tmp_path, environ={})
    assert "line 1" in str(caught.value)
    assert "hunter2" not in str(caught.value)
