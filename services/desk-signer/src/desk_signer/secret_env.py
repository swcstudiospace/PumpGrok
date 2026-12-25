"""The signer's Docker secret loader: ``KEY=VALUE`` lines under ``/run/secrets``.

The signer keeps its own copy of the desk's loader because it may import only
protocol types, typed errors and units from the desk. The rules match
``pumpgrok.config.secret_files``: a variable already set wins, a missing file is
skipped, and an unreadable or malformed file refuses the start without echoing
a value.
"""

from __future__ import annotations

import os
from collections.abc import MutableMapping
from pathlib import Path

from desk_signer.server import SignerConfigError

SECRETS_DIR = Path("/run/secrets")


def load_secret_env(
    name: str,
    directory: Path = SECRETS_DIR,
    environ: MutableMapping[str, str] | None = None,
) -> None:
    """Add the variables of the named secret file to the environment."""
    target = os.environ if environ is None else environ
    try:
        text = (directory / name).read_text(encoding="utf-8")
    except FileNotFoundError:
        return
    except (OSError, UnicodeDecodeError) as exc:
        raise SignerConfigError(f"unreadable secret file: {name} ({type(exc).__name__})") from None
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not separator or not key:
            raise SignerConfigError(f"secret file {name} line {number} is not KEY=VALUE")
        if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        target.setdefault(key, value)
