"""Live adapter factory (LIV-06 dispatch, 18-06 SNIPER half).

The factory is reachable only through the adapter registry
(``pumpgrok.execution.live.registry``, RISK-owned) and only when the live
gate reports open. Construction is currently unreachable in production:
the gate stays closed without an arm, so every live request still falls
back to the paper adapter and ``run --mode live --once`` still exits 3
(D18-1). A closed gate refuses construction here instead of returning a
degraded adapter.

The factory builds nothing at import, holds no key material and makes no
network calls. It never hardcodes an adapter reference: it resolves the
literal name ``"signer"`` through the registry and fails closed when the
registry is absent, holds anything but exactly ``signer``, or resolves
unknown names. Resolution only: the registry returns the signer factory
thunk and this module never calls it (the signer client is RISK-owned).
"""

from __future__ import annotations

from typing import Any

from pumpgrok.core.errors import LiveGateError


#: The single live adapter name this factory resolves through the registry.
SIGNER_NAME = "signer"

#: Probe name used only to prove the registry refuses unknown adapters.
#: It can never name a real adapter.
_UNKNOWN_PROBE_NAME = "__pumpgrok_unknown_adapter__"

__all__ = ["SIGNER_NAME", "build_live_adapter"]


def _registered_names(registry: Any) -> tuple[str, ...] | None:
    """Enumerated registry names, or None when the registry hides enumeration."""
    for attr in ("available", "ADAPTER_NAMES"):
        probe = getattr(registry, attr, None)
        if probe is None:
            continue
        return tuple(probe() if callable(probe) else probe)
    return None


def _resolves_unknown(registry: Any) -> bool:
    """True when the registry resolves a name that can never be registered."""
    try:
        registry.get(_UNKNOWN_PROBE_NAME)
    except Exception:
        return False
    return True


def build_live_adapter(*, gate: Any, now: str) -> Any:
    """Resolve the signer factory thunk through the registry.

    ``gate`` is the live gate; ``now`` is the timestamp it evaluates as
    (``clock.utc_iso()`` at the call site). Refuses with
    :class:`LiveGateError` when the gate is closed, when the registry is
    absent, when it holds anything but exactly ``signer``, or when an
    unknown name resolves. Never returns a degraded adapter.
    """
    unmet = gate.check(now=now)
    if unmet:
        raise LiveGateError(
            "live factory is closed: gate reports "
            f"{len(unmet)} unmet precondition(s): {', '.join(unmet)}"
        )
    try:
        from pumpgrok.execution.live import registry  # noqa: PLC0415 - lazy: RISK-owned
    except ImportError as exc:
        raise LiveGateError(
            "live factory is closed: adapter registry is not available"
        ) from exc
    names = _registered_names(registry)
    if names is not None and tuple(names) != (SIGNER_NAME,):
        raise LiveGateError(
            "live factory is closed: registry holds "
            f"{tuple(names)!r}, expected exactly ({SIGNER_NAME!r},)"
        )
    try:
        factory = registry.get(SIGNER_NAME)
    except LiveGateError:
        raise
    except Exception as exc:
        raise LiveGateError(
            f"live factory is closed: registry cannot resolve {SIGNER_NAME!r}"
        ) from exc
    if factory is None:
        raise LiveGateError(
            f"live factory is closed: registry resolved {SIGNER_NAME!r} to None"
        )
    if names is None and _resolves_unknown(registry):
        raise LiveGateError(
            "live factory is closed: registry resolves unknown adapter names"
        )
    return factory
