"""Serve the desk signer: ``python -m desk_signer`` (LIV-08, LIV-18).

Operator subcommands work on the durable store alone (no key, no send):

- ``pending`` lists frames with no confirmed or failed row;
- ``reconcile`` settles them from chain evidence the operator looked up:
  ``--confirmed REF``, ``--failed REF``, and ``--ref FRAME_ID=REF`` to attach
  a reference recovered from transport logs.

The signer runs only when a human starts it (the ``live`` compose profile or
the signer runbook); nothing in the default paper path launches it. Process
settings come from the environment:

- ``DESK_SIGNER_HOST`` (default ``127.0.0.1``; non-loopback is refused);
- ``DESK_SIGNER_PORT`` (default ``8789``);
- ``DESK_SIGNER_DATA_DIR`` (default ``var/desk-signer``; holds the nonce
  high-water mark and the SIGNED-row store);
- ``DESK_SIGNER_WALLET_ATAS`` (comma-separated wallet ATAs; empty refuses
  every Token-2022 transfer);
- ``DESK_SIGNER_DESTINATIONS`` (comma-separated transfer destinations besides
  the wallet ATAs; with both empty every frame is refused).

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

import argparse
import os
import sys
from pathlib import Path

from desk_signer.attest import AttestationError, load_attest_key
from desk_signer.nonce import NonceWindow
from desk_signer.policy import EnvBlockhashSource, FrameRejected, Policy
from desk_signer.reconcile import recover
from desk_signer.server import SignerConfigError, SignerServer
from desk_signer.store import SignedStore
from desk_signer.transport import SendTransport, default_transport
from pumpgrok.config.secret_files import load_secret_env
from pumpgrok.config.settings import ConfigError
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


def _addresses(raw: str | None) -> frozenset[str]:
    return frozenset(part.strip() for part in (raw or "").split(",") if part.strip())


def _transport() -> SendTransport:
    """Production transport: none is configured, so the refusing default."""
    return default_transport()


def _data_dir() -> Path:
    return Path(os.environ.get("DESK_SIGNER_DATA_DIR", "").strip() or DEFAULT_DATA_DIR)


class _OperatorChain:
    """Chain view made of the outcomes the operator supplied on the command line."""

    def __init__(self, confirmed: list[str], failed: list[str]) -> None:
        self._outcomes = dict.fromkeys(confirmed, SendOutcome.CONFIRMED)
        self._outcomes.update(dict.fromkeys(failed, SendOutcome.FAILED))

    def status_of(self, ref: str) -> SendOutcome | None:
        return self._outcomes.get(ref)


def _operator(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="desk-signer")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("pending", help="list unsettled frames")
    settle = commands.add_parser("reconcile", help="settle frames from chain evidence")
    settle.add_argument("--confirmed", action="append", default=[], metavar="REF")
    settle.add_argument("--failed", action="append", default=[], metavar="REF")
    settle.add_argument("--ref", action="append", default=[], metavar="FRAME_ID=REF")
    args = parser.parse_args(argv)
    store = SignedStore(_data_dir() / "signed-rows.jsonl")
    pending = store.pending_frames()
    if args.command == "pending":
        for frame_id in pending:
            sys.stdout.write(f"{frame_id}\tref={store.latest_ref(frame_id)}\n")
        return EXIT_OK
    if set(args.confirmed) & set(args.failed):
        _say("a ref cannot be both confirmed and failed")
        return EXIT_CONFIG
    attach = [item.partition("=")[::2] for item in args.ref]
    if any(frame_id not in pending or not ref for frame_id, ref in attach):
        _say("--ref takes FRAME_ID=REF for a pending frame")
        return EXIT_CONFIG
    for frame_id, ref in attach:
        store.mark_unknown(frame_id, ref)
    report = recover(store, _OperatorChain(args.confirmed, args.failed))
    for label, frames in (
        ("confirmed", report.confirmed),
        ("failed", report.failed),
        ("pending", report.still_pending),
    ):
        for frame_id in frames:
            sys.stdout.write(f"{label}\t{frame_id}\n")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    """Serve until interrupted, or run one operator subcommand."""
    args = sys.argv[1:] if argv is None else argv
    try:
        load_secret_env("desk_signer_env")
    except ConfigError as exc:
        _say(str(exc))
        return EXIT_CONFIG
    if args:
        return _operator(args)
    try:
        port = _port(os.environ.get("DESK_SIGNER_PORT"))
        attest_key = load_attest_key()
        blockhash = EnvBlockhashSource()
        policy = Policy(
            wallet_atas=_addresses(os.environ.get("DESK_SIGNER_WALLET_ATAS")),
            destinations=_addresses(os.environ.get("DESK_SIGNER_DESTINATIONS")),
            blockhash=blockhash,
        )
    except (SignerConfigError, AttestationError, FrameRejected, ValueError) as exc:
        _say(str(exc))
        return EXIT_CONFIG
    host = os.environ.get("DESK_SIGNER_HOST", "").strip() or DEFAULT_HOST
    data_dir = _data_dir()
    try:
        server = SignerServer(
            host,
            port,
            attest_key=attest_key,
            policy=policy,
            nonces=NonceWindow(data_dir / "nonce.high-water"),
            store=SignedStore(data_dir / "signed-rows.jsonl"),
            transport=_transport(),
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
