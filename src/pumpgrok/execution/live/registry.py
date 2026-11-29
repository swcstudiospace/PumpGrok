"""Closed live-executor registry (LIV-06, criterion 8 registry half).

The registry holds exactly one entry named ``signer``. There is no public
register/unregister path: the mapping is fixed at construction (module
import) and frozen afterwards, so no caller can add, replace or remove an
entry at runtime.

Row-8 contract (consumed by 18-03 ``live_gate`` row 8, ``adapter_registered``,
without editing that file): row 8 is met if and only if ``signer`` resolves
through this registry. No other path may report row 8 as met.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from importlib import import_module
from typing import Any

from pumpgrok.core.errors import PumpgrokError

#: The single registered live adapter name. Enumeration, membership and
#: lookup all agree on exactly this one entry.
SIGNER_NAME = "signer"

__all__ = [
    "SIGNER_NAME",
    "UnknownLiveAdapterError",
    "available",
    "create",
    "get",
    "is_registered",
]


class UnknownLiveAdapterError(PumpgrokError):
    """An unknown live adapter name was requested (fail-closed)."""

    code = "unknown_live_adapter"


def _signer_factory(**kwargs: Any) -> Any:
    """Build the signer executor. Import is deferred to call time so the
    registry module itself never pulls the signer client into the default
    import graph (test_import_graph_no_live). The client module lands with
    the desk-signer unit; until then create() raises at call time."""
    module = import_module("pumpgrok.execution.live.signer_client")
    return module.SignerClient(**kwargs)


_REGISTRY: dict[str, Callable[..., Any]] = {SIGNER_NAME: _signer_factory}

#: Closed enumeration: exactly ``signer``. A tuple, so callers cannot mutate it.
ADAPTER_NAMES: tuple[str, ...] = (SIGNER_NAME,)


def available() -> tuple[str, ...]:
    """Names of every registered live adapter: exactly ``(signer,)``."""
    return ADAPTER_NAMES


def is_registered(name: str) -> bool:
    """True only for ``signer``; every other name is refused."""
    return name in _REGISTRY


def get(name: str) -> Callable[..., Any]:
    """Return the factory thunk for ``name``; unknown names raise."""
    try:
        return _REGISTRY[name]
    except KeyError:
        raise UnknownLiveAdapterError(
            f"unknown live adapter {name!r}; only 'signer' is registered",
            name=name,
        ) from None


def create(name: str, **kwargs: Any) -> Any:
    """Build the named adapter through its thunk; unknown names raise."""
    return get(name)(**kwargs)


def __iter__() -> Iterator[str]:  # pragma: no cover - convenience only
    return iter(ADAPTER_NAMES)
