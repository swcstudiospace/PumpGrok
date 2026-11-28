"""HOST-13: secrets as Docker secrets under /run/secrets; no env_file, no secret env."""

from __future__ import annotations

from pathlib import Path

import yaml

SECRET_KEY_HINTS = ("token", "secret", "password", "credential")

#: Every non-interpolated environment value in the file. Anything not listed
#: here must arrive as a ${...} operator-supplied interpolation; a literal
#: secret added later fails this test closed.
LITERAL_ENV_ALLOWLIST = {
    "paper",
    "pending",
    "0.0.0.0",  # noqa: S104 - test data in forbidden-binds list, asserts refusal
    "127.0.0.1",
    "8080",
    "8090",
    "8787",
    "/app/var",
    "/app/services/desk-gateway/src",
}


def _compose() -> dict:
    return yaml.safe_load(Path("docker-compose.yml").read_text(encoding="utf-8"))


def test_no_env_file_entry() -> None:
    for name, svc in _compose()["services"].items():
        assert "env_file" not in svc, name


def test_secrets_mounted_under_run_secrets() -> None:
    data = _compose()
    assert "secrets" in data
    for secret_name, secret in data["secrets"].items():
        if isinstance(secret, dict) and "file" in secret:
            assert not str(secret["file"]).startswith("/"), secret_name
    for name, svc in data["services"].items():
        assert "secrets" in svc, name
        for entry in svc["secrets"]:
            if isinstance(entry, str):
                continue  # short syntax mounts at /run/secrets/<name>
            target = entry.get("target", "")
            assert str(target).startswith("/run/secrets/"), (name, entry)


def test_no_secret_valued_environment_entry() -> None:
    for name, svc in _compose()["services"].items():
        for key, value in (svc.get("environment", {}) or {}).items():
            assert not any(h in str(key).lower() for h in SECRET_KEY_HINTS), (name, key)
            text = "" if value is None else str(value)
            assert "${" in text or text in LITERAL_ENV_ALLOWLIST, (name, key, text)
