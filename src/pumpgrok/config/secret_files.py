"""Settings delivered as Docker secrets: ``KEY=VALUE`` files under ``/run/secrets``.

docker-compose.yml mounts one secret per scope, and each process loads the scopes
mounted into it before reading its environment. A variable already set in the
process environment wins. A missing file is skipped (outside a container there is
none); an unreadable or malformed one refuses the start. Values never appear in
error messages.
"""

from __future__ import annotations

import os
from collections.abc import MutableMapping
from pathlib import Path

from pumpgrok.config.settings import ConfigError

SECRETS_DIR = Path("/run/secrets")


def load_secret_env(
    *names: str,
    directory: Path = SECRETS_DIR,
    environ: MutableMapping[str, str] | None = None,
) -> None:
    """Add the variables of each named secret file to the environment."""
    target = os.environ if environ is None else environ
    for name in names:
        try:
            text = (directory / name).read_text(encoding="utf-8")
        except FileNotFoundError:
            continue
        except (OSError, UnicodeDecodeError) as exc:
            raise ConfigError([f"unreadable secret file: {name} ({type(exc).__name__})"]) from None
        for number, raw in enumerate(text.splitlines(), start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            key, separator, value = line.partition("=")
            key, value = key.strip(), value.strip()
            if not separator or not key:
                raise ConfigError([f"secret file {name} line {number} is not KEY=VALUE"])
            if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            target.setdefault(key, value)
