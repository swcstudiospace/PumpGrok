"""Live executor registry: exactly one entry, the segregated signer.

Closed mapping holding exactly the ``signer`` entry: the only live executor
registration. Unknown names are refused and enumeration exposes exactly one
entry. Gate row-8 reporting and ``build_adapter`` dispatch consume this
registry in the dispatch plan. No adapter instance is constructed or
registered at import; the registry names what may exist, it instantiates
nothing. No network, no keys, no venue client.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from pumpgrok.core.errors import PumpgrokError

#: The one live executor registration: the segregated desk-signer.
EXECUTOR_SIGNER: Final[str] = "signer"


class UnknownExecutor(PumpgrokError):
    """An unknown live executor was requested; only the signer exists."""

    code = "unknown_executor"


@dataclass(frozen=True)
class ExecutorEntry:
    """One named live executor registration (never an instance)."""

    name: str
    description: str


_ENTRIES: Final[Mapping[str, ExecutorEntry]] = MappingProxyType(
    {
        EXECUTOR_SIGNER: ExecutorEntry(
            name=EXECUTOR_SIGNER,
            description="Segregated single-send desk-signer over loopback IPC (LIV-08).",
        )
    }
)


def entry_names() -> tuple[str, ...]:
    """Every registered live executor name: exactly the signer."""
    return tuple(_ENTRIES)


def contains(name: str) -> bool:
    """True iff the name is a registered live executor."""
    return name in _ENTRIES


def resolve(name: str) -> ExecutorEntry:
    """Return the entry for one name; refuse unknown names (fail closed)."""
    try:
        return _ENTRIES[name]
    except KeyError as exc:
        raise UnknownExecutor(f"unknown live executor {name!r}") from exc
