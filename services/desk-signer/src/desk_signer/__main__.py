"""Serve the desk signer: ``python -m desk_signer`` (LIV-08, LIV-18).

The signer runs only when a human starts it (the ``live`` compose profile or
the signer runbook); nothing in the default paper path launches it. Process
settings come from the environment:

- ``DESK_SIGNER_HOST`` (default ``127.0.0.1``; non-loopback is refused);
- ``DESK_SIGNER_PORT`` (default ``8789``);
- ``DESK_SIGNER_DATA_DIR`` (default ``var/desk-signer``; holds the nonce
  high-water mark and the SIGNED-row store);
- ``DESK_SIGNER_WALLET_ATAS`` (comma-separated wallet ATAs; empty refuses
  every Token-2022 transfer).

Key material arrives only through the process environment and is never
logged:

- ``DESK_SIGNER_ATTEST_KEY`` (required, at least 32 bytes);
- ``DESK_SIGNER_BLOCKHASH`` (required; the signer-owned recent blockhash,
  never a desk-supplied one).

Exit codes: 0 after a clean stop, 1 for bad configuration with the reason on
stderr. The default send transport refuses: without a wired chain sender the
signer persists SIGNED rows and answers UNKNOWN, never a faked success.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from desk_signer.attest import AttestationError, load_attest_key
from desk_signer.nonce import NonceWindow
from desk_signer.policy import EnvBlockhashSource, FrameRejected, Policy
from desk_signer.server import SendFn, SignerConfigError, SignerServer
from desk_signer.store import SignedStore
from pumpgrok.core.signer_protocol import SendOutcome

EXIT_OK = 0
EXIT_CONFIG = 1

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8789
MAX_PORT = 65535
DEFAULT_DATA_DIR = "var/desk-signer"


def _say(message: str) -> None:
    sys.stderr.write(f"desk-signer: {message}\n")
    sys.stderr.flush()


def _port(raw: str | None) -> int:
    text = (raw or "").strip() or str(DEFAULT_PORT)
    try:
        port = int(text)
    except ValueError:
        raise SignerConfigError(f"DESK_SIGNER_PORT {text!r} is not an integer") from None
    if not 1 <= port <= MAX_PORT:
        raise SignerConfigError(f"DESK_SIGNER_PORT {port} is outside 1..{MAX_PORT}")
    return port


def _wallet_atas(raw: str | None) -> frozenset[str]:
    return frozenset(part.strip() for part in (raw or "").split(",") if part.strip())


def _refusing_send(canonical: bytes) -> tuple[SendOutcome, str]:
    raise SignerConfigError(
        f"no send transport is wired for {len(canonical)} approved bytes; "
        "wire the chain sender per the signer runbook"
    )


def _send_fn() -> SendFn:
    return _refusing_send


def main() -> int:
    """Load settings from the environment and serve until interrupted."""
    try:
        port = _port(os.environ.get("DESK_SIGNER_PORT"))
        attest_key = load_attest_key()
        blockhash = EnvBlockhashSource()
        policy = Policy(
            wallet_atas=_wallet_atas(os.environ.get("DESK_SIGNER_WALLET_ATAS")),
            blockhash=blockhash,
        )
    except (SignerConfigError, AttestationError, FrameRejected, ValueError) as exc:
        _say(str(exc))
        return EXIT_CONFIG
    host = os.environ.get("DESK_SIGNER_HOST", "").strip() or DEFAULT_HOST
    data_dir = Path(os.environ.get("DESK_SIGNER_DATA_DIR", "").strip() or DEFAULT_DATA_DIR)
    try:
        server = SignerServer(
            host,
            port,
            attest_key=attest_key,
            policy=policy,
            nonces=NonceWindow(data_dir / "nonce.high-water"),
            store=SignedStore(data_dir / "signed-rows.jsonl"),
            send=_send_fn(),
        )
    except (SignerConfigError, ValueError) as exc:
        _say(str(exc))
        return EXIT_CONFIG
    _say(f"serving on {host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
