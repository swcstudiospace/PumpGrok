"""Seat manifest loading: roster YAML files become BotManifests (B6a, SKILL-003).

Each ``bot-*.yaml`` roster carries an additive ``manifest:`` block with the
ROSTER section 5 fields. ``allowed_tools`` is never written in the block:
the loader derives it from the roster's own ``tools:`` list plus the
desk.* core eight in ``_core.yaml`` (``ToolGrant`` name plus side_effect),
so tool names stay in exactly one place. The loader fails closed: a missing
manifest block, an unknown seat file, or anything other than exactly the ten
expected seats raises instead of skipping.

``effective_roster`` and ``transport_map`` are the gateway projection
helpers (TOOL-010): the effective tool list for one seat and the
transport-name map built from the roster entries (never by reversing a
string replace, since names contain underscores).
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from pumpgrok.core.bot import BotManifest, ToolGrant

EXPECTED_SEAT_IDS: tuple[str, ...] = (
    "bot-00-chief",
    "bot-01-scout",
    "bot-02-risk",
    "bot-03-whale",
    "bot-04-sniper",
    "bot-05-rug",
    "bot-06-exit",
    "bot-07-shill",
    "bot-08-signal",
    "bot-09-journal",
)

_CORE_FILE = "_core.yaml"


def _read_doc(path: Path) -> dict[str, Any]:
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError(f"{path.name}: roster is not valid YAML: {exc}") from exc
    if not isinstance(doc, dict):
        raise ValueError(f"{path.name}: roster must be a YAML mapping")
    return doc


def _tool_entries(doc: dict[str, Any], path: Path) -> list[dict[str, Any]]:
    tools = doc.get("tools")
    if not isinstance(tools, list) or not tools:
        raise ValueError(f"{path.name}: roster must list a non-empty 'tools'")
    for entry in tools:
        if not isinstance(entry, dict) or not entry.get("name"):
            raise ValueError(f"{path.name}: every tool entry needs a name")
    return tools


def _grants(entries: list[dict[str, Any]], path: Path) -> list[ToolGrant]:
    grants = []
    for entry in entries:
        try:
            grants.append(ToolGrant(name=entry["name"], side_effect=entry["side_effect"]))
        except (KeyError, ValidationError) as exc:
            raise ValueError(
                f"{path.name}: tool {entry.get('name')!r} needs a valid side_effect: {exc}"
            ) from exc
    return grants


#: Parsed manifests by roster content: (file name, sha256 of its bytes) for
#: the core file and every bot-*.yaml, in load order. Roster files are
#: configuration read on every replay runtime build; re-parsing the same
#: bytes on every call is pure repetition, and the content key means a
#: changed roster is always re-read and re-validated in full.
_MANIFEST_CACHE: dict[tuple[tuple[str, str], ...], dict[str, BotManifest]] = {}


def _roster_key(contracts_dir: Path) -> tuple[tuple[str, str], ...]:
    """Content key of one roster directory: names plus per-file digests."""
    paths = [contracts_dir / _CORE_FILE, *sorted(contracts_dir.glob("bot-*.yaml"))]
    return tuple((path.name, hashlib.sha256(path.read_bytes()).hexdigest()) for path in paths)


def load_bot_manifests(contracts_dir: Path) -> dict[str, BotManifest]:
    """Load exactly the ten seat manifests, merging _core into allowed_tools.

    Results are cached in-process by roster content (see _MANIFEST_CACHE);
    the returned dict is a fresh copy each call, so a caller sorting or
    filtering it cannot disturb the cache or another caller.
    """
    contracts_dir = Path(contracts_dir)
    try:
        key = _roster_key(contracts_dir)
    except OSError:
        key = None
    if key is not None and key in _MANIFEST_CACHE:
        return dict(_MANIFEST_CACHE[key])
    manifests = _load_bot_manifests(contracts_dir)
    if key is not None:
        _MANIFEST_CACHE[key] = manifests
    return dict(manifests)


def _load_bot_manifests(contracts_dir: Path) -> dict[str, BotManifest]:
    """The uncached load: parse and validate every roster file in full."""
    core_doc = _read_doc(contracts_dir / _CORE_FILE)
    core_entries = _tool_entries(core_doc, contracts_dir / _CORE_FILE)

    manifests: dict[str, BotManifest] = {}
    for path in sorted(contracts_dir.glob("bot-*.yaml")):
        doc = _read_doc(path)
        seat = doc.get("seat")
        block = doc.get("manifest")
        if not isinstance(block, dict):
            raise ValueError(f"{path.name}: roster needs an additive 'manifest' block (B6a)")
        if not isinstance(seat, str) or seat != block.get("id"):
            raise ValueError(
                f"{path.name}: roster seat {seat!r} != manifest id {block.get('id')!r}"
            )
        own_entries = _tool_entries(doc, path)
        grants = _grants(own_entries, path) + _grants(core_entries, path)
        try:
            manifests[seat] = BotManifest.model_validate({**block, "allowed_tools": grants})
        except ValidationError as exc:
            raise ValueError(f"{path.name}: manifest does not validate: {exc}") from exc

    missing = [sid for sid in EXPECTED_SEAT_IDS if sid not in manifests]
    if missing:
        raise ValueError(f"seat manifests missing (no silent skip): {missing}")
    extra = [sid for sid in manifests if sid not in EXPECTED_SEAT_IDS]
    if extra:
        raise ValueError(f"unknown seat manifests (no silent skip): {extra}")
    return {sid: manifests[sid] for sid in EXPECTED_SEAT_IDS}


def effective_roster(contracts_dir: Path, seat_id: str) -> list[dict[str, Any]]:
    """Raw tool entries for one seat: its own tools plus the core eight."""
    contracts_dir = Path(contracts_dir)
    doc = _read_doc(contracts_dir / f"{seat_id}.yaml")
    core_doc = _read_doc(contracts_dir / _CORE_FILE)
    own = _tool_entries(doc, contracts_dir / f"{seat_id}.yaml")
    core = _tool_entries(core_doc, contracts_dir / _CORE_FILE)
    if doc.get("core") is True:
        return [dict(entry) for entry in own + core]
    return [dict(entry) for entry in own]


def roster_tool_names(contracts_dir: Path, seat_id: str) -> frozenset[str]:
    """Tool names one seat's roster lists (own tools, plus the core eight when core: true).

    Only the ten seat ids are accepted, so a typo cannot read an arbitrary roster file.
    """
    if seat_id not in EXPECTED_SEAT_IDS:
        raise ValueError(f"unknown seat {seat_id!r}")
    return frozenset(entry["name"] for entry in effective_roster(contracts_dir, seat_id))


def transport_name(dotted: str) -> str:
    """Exposure-time transport name: dots become underscores (R19)."""
    return dotted.replace(".", "_")


def transport_map(contracts_dir: Path, seat_id: str) -> dict[str, str]:
    """Map transport names back to dotted ids from the roster entries.

    Built forward from the seat roster, never by reversing a string replace:
    names contain underscores (``onchain.token_metadata``), so the reverse
    mapping is ambiguous.
    """
    mapping: dict[str, str] = {}
    for entry in effective_roster(contracts_dir, seat_id):
        mapping[transport_name(entry["name"])] = entry["name"]
    return mapping
