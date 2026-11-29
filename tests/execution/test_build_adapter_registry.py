"""build_adapter registry dispatch (LIV-06 dispatch, criterion 8 SNIPER half).

Closed gate always yields the paper adapter, never the live factory.
An open gate reaches the live factory through the adapter registry:
the dispatch resolves the literal name ``signer`` and fails closed
when the registry is absent, holds anything but exactly ``signer``,
or resolves unknown names. ASCII only, no network use.
"""

from __future__ import annotations

import ast
import sys
import types
from pathlib import Path

import pytest

from pumpgrok.core.errors import LiveGateError
from pumpgrok.core.ids import IdFactory
from pumpgrok.core.risk_budget import RiskBudget
from pumpgrok.execution import PaperAdapter, build_adapter
from pumpgrok.execution.live.live_gate import LiveGate
from pumpgrok.ledger.store import LedgerStore
from pumpgrok.replay.clock import FixtureClock
from pumpgrok.replay.rng import make_rng
from pumpgrok.risk.engine import RiskEngine

EPOCH_START = 1767225600.0  # 2026-01-01T00:00:00Z
NOW = "2026-10-20T00:00:00Z"
FACTORY_MODULE = "pumpgrok.execution.live_factory"
REGISTRY_MODULE = "pumpgrok.execution.live.registry"
SRC = Path(__file__).resolve().parents[2] / "src" / "pumpgrok"

FORBIDDEN_SYMBOLS = ("solders", "solana", "sendTransaction", "Keypair")
NETWORK_ROOTS = frozenset(
    {
        "aiohttp",
        "http",
        "httpx",
        "requests",
        "socket",
        "solana",
        "solders",
        "ssl",
        "urllib",
        "websocket",
        "websockets",
    }
)


@pytest.fixture(autouse=True)
def _no_live_factory_leak():
    """Importing the factory must never leak into the execution package.

    tests/safety/test_no_live_adapter_registered.py asserts no ``live*``
    name beyond ``live`` itself on the package; importing
    ``pumpgrok.execution.live_factory`` in-process would add one, so every
    test that triggers the open path cleans up after itself.
    """
    pkg = sys.modules.get("pumpgrok.execution")
    had_module = FACTORY_MODULE in sys.modules
    had_attr = pkg is not None and "live_factory" in vars(pkg)
    yield
    if not had_module:
        sys.modules.pop(FACTORY_MODULE, None)
    if not had_attr and pkg is not None and "live_factory" in vars(pkg):
        delattr(pkg, "live_factory")


def _harness(tmp_path: Path):
    """One factory-built paper stack over a scratch ledger and engine."""
    clock = FixtureClock(start=EPOCH_START)
    ids = IdFactory(clock, make_rng())
    store = LedgerStore(tmp_path / "ledger.sqlite")
    risk = RiskEngine(store=store, budget=RiskBudget(), ids=ids, clock=clock)
    return clock, ids, store, risk


def _closed_gate(tmp_path: Path) -> LiveGate:
    """A gate that stays closed: paper mode, no env flag, empty root."""
    return LiveGate(mode="paper", environ={}, root=tmp_path)


def _nearly_open_gate(tmp_path: Path) -> LiveGate:
    """Rows 1, 2, 5 and 6 met; rows 3, 4, 7 (and 8, 9) still unmet: closed."""
    return LiveGate(
        mode="live",
        environ={"PUMPGROK_LIVE_ENABLE": "1"},
        root=tmp_path,
        live_enabled=True,
        wallet_allowlist=("W1111111111111111111111111111111111111111111",),
        notional_cap_lamports=1_000_000,
    )


class _RecordingGate:
    """Gate double with a scripted check result; records every call."""

    def __init__(self, unmet: list[str]) -> None:
        self._unmet = list(unmet)
        self.calls: list[str] = []

    def check(self, *, now: str) -> list[str]:
        self.calls.append(now)
        return list(self._unmet)


def _fake_registry(sentinel: object, names: tuple[str, ...] | None) -> types.ModuleType:
    """Registry double holding exactly ``names``; ``get`` records lookups."""
    module = types.ModuleType(REGISTRY_MODULE)
    module.SIGNER_NAME = "signer"  # type: ignore[attr-defined]
    lookups: list[str] = []
    module.lookups = lookups  # type: ignore[attr-defined]
    if names is not None:
        module.ADAPTER_NAMES = names  # type: ignore[attr-defined]

        def available() -> tuple[str, ...]:
            return names

        module.available = available  # type: ignore[attr-defined]

    def get(name: str) -> object:
        lookups.append(name)
        if names is None or name in names:
            return sentinel
        raise LookupError(f"unknown live adapter {name!r}")

    module.get = get  # type: ignore[attr-defined]
    return module


def _install_registry(monkeypatch: pytest.MonkeyPatch, registry: object) -> None:
    """Point both the module cache and the parent package at the double.

    ``from package import name`` prefers the parent attribute when it is
    already set (for example by an earlier real import in the same
    process), so both layers are patched and monkeypatch restores them.
    """
    monkeypatch.setitem(sys.modules, REGISTRY_MODULE, registry)
    import pumpgrok.execution.live as live_pkg  # noqa: PLC0415 - must run after sys.modules patch above

    if registry is None:
        monkeypatch.delattr(live_pkg, "registry", raising=False)
    else:
        monkeypatch.setattr(live_pkg, "registry", registry, raising=False)


def _build_kwargs(tmp_path: Path):
    clock, ids, store, risk = _harness(tmp_path)
    return {
        "store": store,
        "risk": risk,
        "ids": ids,
        "clock": clock,
        "rng": make_rng(),
    }


def test_closed_gate_yields_paper_adapter(tmp_path: Path) -> None:
    """LIV-06: a closed gate never reaches the live factory."""
    gate = _closed_gate(tmp_path)
    assert gate.check(now=NOW) != []
    adapter = build_adapter(object(), **_build_kwargs(tmp_path), live_gate=gate)
    assert type(adapter).__name__ == "PaperAdapter"
    assert isinstance(adapter, PaperAdapter)
    assert FACTORY_MODULE not in sys.modules


def test_closed_gate_with_rows_1_2_5_6_met_still_yields_paper(tmp_path: Path) -> None:
    """LIV-06: rows 3, 4, 7 unmet keep the gate closed, so paper is built."""
    gate = _nearly_open_gate(tmp_path)
    assert gate.check(now=NOW) != []
    adapter = build_adapter(object(), **_build_kwargs(tmp_path), live_gate=gate)
    assert type(adapter).__name__ == "PaperAdapter"
    assert FACTORY_MODULE not in sys.modules


def test_no_gate_takes_default_paper_path(tmp_path: Path) -> None:
    """Without a gate the paper path runs exactly as before (LIV-06)."""
    adapter = build_adapter(object(), **_build_kwargs(tmp_path))
    assert type(adapter).__name__ == "PaperAdapter"
    assert FACTORY_MODULE not in sys.modules


def test_closed_gate_is_consulted_and_registry_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The dispatch asks the gate; a closed answer never touches the registry."""
    gate = _RecordingGate(unmet=["adapter_registered"])
    _install_registry(monkeypatch, None)
    adapter = build_adapter(object(), **_build_kwargs(tmp_path), live_gate=gate)
    assert type(adapter).__name__ == "PaperAdapter"
    assert len(gate.calls) == 1
    assert FACTORY_MODULE not in sys.modules


def test_open_gate_reaches_factory_through_registry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """LIV-06: an open gate resolves the literal ``signer`` via the registry."""
    sentinel = object()
    _install_registry(monkeypatch, _fake_registry(sentinel, ("signer",)))
    gate = _RecordingGate(unmet=[])
    adapter = build_adapter(object(), **_build_kwargs(tmp_path), live_gate=gate)
    assert adapter is sentinel
    # Dispatch consults the gate, then the factory verifies it again: the
    # same instant is evaluated twice, never zero times, never once.
    assert len(gate.calls) == 2
    assert gate.calls[0] == gate.calls[1]
    registry = sys.modules[REGISTRY_MODULE]
    assert registry.lookups == ["signer"]


def test_open_gate_with_extra_adapter_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Anything but exactly ``signer`` in the registry fails closed."""
    _install_registry(monkeypatch, _fake_registry(object(), ("signer", "other")))
    with pytest.raises(LiveGateError):
        build_adapter(object(), **_build_kwargs(tmp_path), live_gate=_RecordingGate([]))


def test_open_gate_with_unknown_resolving_registry_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without enumeration, a registry that resolves unknown names is refused."""
    sentinel = object()
    registry = _fake_registry(sentinel, None)
    _install_registry(monkeypatch, registry)
    with pytest.raises(LiveGateError):
        build_adapter(object(), **_build_kwargs(tmp_path), live_gate=_RecordingGate([]))


def test_open_gate_with_missing_signer_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A registry that cannot resolve ``signer`` fails closed, never degraded."""
    _install_registry(monkeypatch, _fake_registry(object(), ()))
    with pytest.raises(LiveGateError):
        build_adapter(object(), **_build_kwargs(tmp_path), live_gate=_RecordingGate([]))


def test_open_gate_without_registry_module_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An absent registry fails closed instead of returning a degraded adapter."""
    _install_registry(monkeypatch, None)
    with pytest.raises(LiveGateError, match="registry is not available"):
        build_adapter(object(), **_build_kwargs(tmp_path), live_gate=_RecordingGate([]))


def test_factory_refuses_closed_gate_directly(tmp_path: Path) -> None:
    """The factory itself refuses a closed gate rather than degrading."""
    from pumpgrok.execution.live_factory import build_live_adapter  # noqa: PLC0415 - lazy: keeps import side-effect-free per test below

    with pytest.raises(LiveGateError, match="gate reports"):
        build_live_adapter(gate=_closed_gate(tmp_path), now=NOW)


def test_factory_import_builds_nothing(tmp_path: Path) -> None:
    """Importing the factory neither builds adapters nor pulls the registry."""
    had_registry = REGISTRY_MODULE in sys.modules
    import pumpgrok.execution.live_factory as factory  # noqa: PLC0415 - intentional: asserts import pulls no registry

    assert factory.SIGNER_NAME == "signer"
    assert (REGISTRY_MODULE in sys.modules) is had_registry


def test_factory_with_unenumerated_refusing_registry_builds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No enumeration plus a probe refusal means a closed single registry: build."""
    from pumpgrok.execution.live_factory import build_live_adapter  # noqa: PLC0415 - lazy: keeps import side-effect-free per fixture

    sentinel = object()
    module = types.ModuleType(REGISTRY_MODULE)

    def get(name: str) -> object:
        if name == "signer":
            return sentinel
        raise LookupError(f"unknown live adapter {name!r}")

    module.get = get  # type: ignore[attr-defined]
    _install_registry(monkeypatch, module)
    assert build_live_adapter(gate=_RecordingGate([]), now=NOW) is sentinel


def test_factory_passthrough_live_gate_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A registry LiveGateError propagates raw, never wrapped or degraded."""
    from pumpgrok.execution.live_factory import build_live_adapter  # noqa: PLC0415 - lazy: keeps import side-effect-free per fixture

    module = types.ModuleType(REGISTRY_MODULE)
    module.ADAPTER_NAMES = ("signer",)  # type: ignore[attr-defined]

    def get(name: str) -> object:
        raise LiveGateError("registry gate closed")

    module.get = get  # type: ignore[attr-defined]
    _install_registry(monkeypatch, module)
    with pytest.raises(LiveGateError, match="registry gate closed"):
        build_live_adapter(gate=_RecordingGate([]), now=NOW)


def test_factory_wraps_lookup_failure_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A registry lookup failure is wrapped closed, never propagated raw."""
    from pumpgrok.execution.live_factory import build_live_adapter  # noqa: PLC0415 - lazy: keeps import side-effect-free per fixture

    module = types.ModuleType(REGISTRY_MODULE)
    module.ADAPTER_NAMES = ("signer",)  # type: ignore[attr-defined]

    def get(name: str) -> object:
        raise LookupError(f"unknown live adapter {name!r}")

    module.get = get  # type: ignore[attr-defined]
    _install_registry(monkeypatch, module)
    with pytest.raises(LiveGateError, match="cannot resolve 'signer'"):
        build_live_adapter(gate=_RecordingGate([]), now=NOW)


def test_factory_refuses_none_resolution(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A registry resolving ``signer`` to None is refused, never returned."""
    from pumpgrok.execution.live_factory import build_live_adapter  # noqa: PLC0415 - lazy: keeps import side-effect-free per fixture

    module = types.ModuleType(REGISTRY_MODULE)
    module.ADAPTER_NAMES = ("signer",)  # type: ignore[attr-defined]
    module.get = lambda name: None  # type: ignore[attr-defined]
    _install_registry(monkeypatch, module)
    with pytest.raises(LiveGateError, match="resolved 'signer' to None"):
        build_live_adapter(gate=_RecordingGate([]), now=NOW)


def test_factory_holds_no_signing_or_network_surface() -> None:
    """D18-1: the factory holds no key material and makes no network calls."""
    path = SRC / "execution" / "live_factory.py"
    source = path.read_text(encoding="utf-8")
    for symbol in FORBIDDEN_SYMBOLS:
        assert symbol not in source, symbol
    tree = ast.parse(source, filename=str(path))
    roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                roots.add(item.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    assert roots.isdisjoint(NETWORK_ROOTS), sorted(roots & NETWORK_ROOTS)
