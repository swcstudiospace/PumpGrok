"""LIV-08/LIV-11, desk half: the signer stands alone.

Policy refusals for frames that bypass the desk are proven in the
desk-signer service suite (LIV-18), which crafts bypass frames straight at
the policy with no desk involved. This file pins the structural preconditions
that make that proof sufficient: the signer imports only its allowlisted desk
modules, and the desk tree gains no signing import, symbol, key material, or
signer import.
"""

import ast
from pathlib import Path

import pytest

from pumpgrok.core.signer_protocol import (
    MAX_SEND_RETRIES,
    SendOutcome,
    may_retry,
)
from pumpgrok.execution.live.registry import (
    ADAPTER_NAMES,
    SIGNER_NAME,
    UnknownLiveAdapterError,
    available,
    create,
    get,
    is_registered,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src" / "pumpgrok"
SIGNER_SRC = REPO_ROOT / "services" / "desk-signer" / "src" / "desk_signer"
LIVE_DIR = SRC / "execution" / "live"

#: The only desk modules the segregated signer may import (pinned literally).
ALLOWED_PUMPGROK_IMPORTS = frozenset(
    {
        "pumpgrok.core.errors",
        "pumpgrok.core.signer_protocol",
        "pumpgrok.core.units",
    }
)

#: Quarantine rule mirror: fund-moving symbols stay out of the desk tree
#: outside the refusing live stub (see test_no_signing_outside_live_stub.py).
FORBIDDEN_NAMES = frozenset({"sign", "send_transaction", "sendTransaction", "Keypair"})
EXEMPT_PREFIX = "execution/live/"
DECODE_ONLY_MODULE = "core/ed25519_point.py"

#: Substrings that must never appear anywhere under src/pumpgrok.
FORBIDDEN_SUBSTRINGS = ("sendTransaction", "Keypair")

#: Owner-approved amendment (2026-11-29, INV-S-01): the one module that may
#: import solders, for transaction decoding and unsigned-transaction
#: construction only. The import stays forbidden everywhere else.
TX_BUILDER_MODULE = "execution/live/tx_builder.py"

#: Names tx_builder may import from solders: decode/inspection types only.
#: No key-generation, key-loading or signing type appears here by
#: construction; extending this list is a deliberate amendment act.
TX_BUILDER_SOLDERS_ALLOWLIST = frozenset({"VersionedTransaction", "MessageV0"})

#: Signing symbols tx_builder must never name (INV-S-01, 2026-11-29 amendment).
TX_BUILDER_FORBIDDEN_NAMES = frozenset(
    {"Keypair", "Signer", "sign", "sign_message", "sign_transaction"}
)


def _pumpgrok_modules(path: Path) -> set[str]:
    """Every absolute ``pumpgrok.*`` module one file imports."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                if item.name == "pumpgrok" or item.name.startswith("pumpgrok."):
                    found.add(item.name)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if (node.level or 0) == 0 and (module == "pumpgrok" or module.startswith("pumpgrok.")):
                found.add(module)
    return found


def _names_of(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, ast.Attribute):
        return [node.attr]
    if isinstance(node, ast.alias):
        names = [node.name.split(".")[-1]]
        if node.asname:
            names.append(node.asname)
        return names
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return [node.name]
    if isinstance(node, ast.arg):
        return [node.arg]
    if isinstance(node, ast.keyword):
        return [node.arg] if node.arg else []
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    return []


def _ed25519_import(node: ast.AST) -> bool:
    if isinstance(node, ast.Import):
        return any("ed25519" in item.name.split(".") for item in node.names)
    if isinstance(node, ast.ImportFrom):
        parts = node.module.split(".") if node.module else []
        return "ed25519" in parts or any(item.name == "ed25519" for item in node.names)
    return False


def test_signer_imports_only_allowlisted_desk_modules() -> None:
    """The signer reads protocol types, typed errors, and units — nothing else."""
    assert SIGNER_SRC.is_dir(), "desk-signer service source is missing"
    actual: set[str] = set()
    for path in sorted(SIGNER_SRC.rglob("*.py")):
        actual.update(_pumpgrok_modules(path))
    assert actual == ALLOWED_PUMPGROK_IMPORTS


def test_desk_tree_holds_no_signing_symbol() -> None:
    """Mirror of the quarantine rule: no fund-moving symbol outside the stub."""
    found: list[str] = []
    for path in sorted(SRC.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        rel = path.relative_to(SRC).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        if not rel.startswith(EXEMPT_PREFIX):
            for node in ast.walk(tree):
                for name in _names_of(node):
                    if name in FORBIDDEN_NAMES:
                        found.append(f"{rel}:{node.lineno}: signing symbol {name!r}")
        if rel != DECODE_ONLY_MODULE:
            for node in ast.walk(tree):
                if _ed25519_import(node):
                    found.append(f"{rel}:{node.lineno}: ed25519 import")
    assert found == []


def test_desk_tree_holds_no_key_material_or_venue_import() -> None:
    """No key storage, venue SDK, or signer secret sourcing under src/pumpgrok."""
    offenders: list[str] = []
    for path in sorted(SRC.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        rel = path.relative_to(SRC).as_posix()
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.lstrip()
            if rel != TX_BUILDER_MODULE and (
                stripped.startswith("from solders") or stripped.startswith("import solders")
            ):
                offenders.append(f"{rel}:{lineno}: solders import")
            if stripped.startswith("from solana") or stripped.startswith("import solana"):
                offenders.append(f"{rel}:{lineno}: solana import")
            for token in FORBIDDEN_SUBSTRINGS:
                if token in line:
                    offenders.append(f"{rel}:{lineno}: forbidden {token!r}")
            if "DESK_SIGNER_ATTEST_KEY" in line or "DESK_SIGNER_BLOCKHASH" in line:
                offenders.append(f"{rel}:{lineno}: signer secret sourced in the desk")
    assert offenders == []


def test_tx_builder_names_no_signing_symbol() -> None:
    """INV-S-01 amendment (2026-11-29): tx_builder decodes with solders only.

    The one module allowed to import solders must name no signing symbol and
    must import nothing from solders beyond the decode/inspection allowlist,
    so no key-generation or key-loading symbol can enter through it.
    """
    path = SRC / TX_BUILDER_MODULE
    assert path.is_file(), "tx_builder module is missing"
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    named = [name for node in ast.walk(tree) for name in _names_of(node)]
    offenders = sorted({name for name in named if name in TX_BUILDER_FORBIDDEN_NAMES})
    assert offenders == [], f"tx_builder names signing symbols: {offenders}"
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                if item.name == "solders" or item.name.startswith("solders."):
                    imported.add(item.name.split(".")[-1])
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module == "solders" or module.startswith("solders."):
                imported.update(item.name for item in node.names)
    assert imported, "tx_builder no longer imports solders; the exemption is unused"
    assert imported <= TX_BUILDER_SOLDERS_ALLOWLIST, (
        "tx_builder imports solders names outside the decode allowlist: "
        f"{sorted(imported - TX_BUILDER_SOLDERS_ALLOWLIST)}"
    )


def test_desk_does_not_import_the_signer_service() -> None:
    """The desk never imports the segregated service package."""
    offenders: list[str] = []
    for path in sorted(SRC.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        rel = path.relative_to(SRC).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                if any(n.name.split(".")[0] == "desk_signer" for n in node.names):
                    offenders.append(f"{rel}:{node.lineno}: desk_signer import")
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                is_local = (node.level or 0) != 0
                if not is_local and (module == "desk_signer" or module.startswith("desk_signer.")):
                    offenders.append(f"{rel}:{node.lineno}: desk_signer import")
    assert offenders == []


def test_live_package_holds_no_secret_sourcing() -> None:
    """The live package never reads the environment for secrets itself."""
    offenders: list[str] = []
    for path in sorted(LIVE_DIR.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr in {"environ", "getenv"}:
                value = node.value
                if isinstance(value, ast.Name) and value.id == "os":
                    offenders.append(f"{path.name}:{node.lineno}: os secret sourcing")
    assert offenders == []


def test_client_implements_the_single_send_protocol() -> None:
    """The desk client satisfies the protocol with zero retries, structurally."""
    assert MAX_SEND_RETRIES == 0
    for outcome in (SendOutcome.CONFIRMED, SendOutcome.FAILED, SendOutcome.UNKNOWN):
        for attempt in (0, 1, 2):
            assert may_retry(outcome, attempt) is False


def test_registry_holds_exactly_the_signer_entry() -> None:
    """The live registry names one adapter: the segregated signer."""
    assert available() == ADAPTER_NAMES == (SIGNER_NAME,) == ("signer",)
    assert is_registered("signer") is True
    assert is_registered("paper") is False
    with pytest.raises(UnknownLiveAdapterError):
        get("paper")
    with pytest.raises(UnknownLiveAdapterError):
        create("paper")
