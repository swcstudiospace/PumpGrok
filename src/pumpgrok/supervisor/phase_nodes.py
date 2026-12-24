"""Persisted phase nodes for supervisor work (graph-phase continuum).

A node records where one piece of work stands so a restarted process continues from the
ledger file, not from memory: ``active`` while it runs, ``held`` when it is blocked (with
its reason and, when it may be reproposed on its own, ``resume_at``), ``landed`` once it is
done. Held work stays on record; it is never dropped silently.

Nodes live in the ledger's meta table, beside the hash chain: they add no event type and
do not change a replay's events hash. The order, fill and escalation rows remain the
evidence for what happened.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any, Literal

from pumpgrok.core.errors import CorruptState

if TYPE_CHECKING:
    from pumpgrok.ledger.store import LedgerStore

__all__ = ["Phase", "read_node", "write_node"]

Phase = Literal["active", "held", "landed"]

_PREFIX = "node|"


def read_node(store: LedgerStore, node_id: str) -> dict[str, Any] | None:
    """The stored node, or None when this work was never recorded; corrupt raises."""
    raw = store.get_meta(_PREFIX + node_id)
    if raw is None:
        return None
    try:
        node = json.loads(raw)
    except ValueError as exc:
        raise CorruptState(f"phase node {node_id} is not JSON") from exc
    if not isinstance(node, dict) or node.get("phase") not in ("active", "held", "landed"):
        raise CorruptState(f"phase node {node_id} has no valid phase")
    return node


def write_node(store: LedgerStore, node_id: str, phase: Phase, **fields: Any) -> None:
    """Replace one node with its new phase and the facts that justify it."""
    store.set_meta(_PREFIX + node_id, json.dumps({"phase": phase, **fields}, sort_keys=True))
