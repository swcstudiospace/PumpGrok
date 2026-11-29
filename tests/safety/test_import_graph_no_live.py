"""LIV-01 import-graph proof: no guarded path reaches the live adapter.

Transitive AST reachability over src/pumpgrok. Guarded roots are the
backtest package, the paper adapter, the upgrade package, the supervisor
package and the CLI. The test resolves the import closure of each root
and asserts no path in the closure reaches the quarantined module
pumpgrok.execution.live.live_adapter or names the LiveAdapterStub
symbol. Imports of the gate module live_gate stay allowed because the
CLI refusal and the weekly report read the gate without reaching an
adapter. Modules under src/pumpgrok/execution/live/ additionally import
no network client and open no socket. Offline only, ASCII only.
Each module also depends on every parent package __init__, because importing a child executes it.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src" / "pumpgrok"
LIVE_DIR = SRC / "execution" / "live"

#: Owner-approved amendment (2026-11-29, INV-S-01): the one live-package
#: module whose solders import is not a network-client finding. solders is
#: used there for offline transaction decoding only; every other network
#: root stays banned in every live file, tx_builder included.
TX_BUILDER_MODULE = "execution/live/tx_builder.py"

QUARANTINE_MODULE = "pumpgrok.execution.live.live_adapter"
QUARANTINE_SYMBOL = "LiveAdapterStub"
GATE_MODULE = "pumpgrok.execution.live.live_gate"
GATE_PACKAGE = "pumpgrok.execution.live"
REGISTRY_MODULE = "pumpgrok.execution.live.registry"
LAZY_FACTORY_MODULE = "pumpgrok.execution.live_factory"
CLI_ROOT = "pumpgrok.cli"

GUARDED_PREFIXES = (
    "pumpgrok.backtest",
    "pumpgrok.upgrade",
    "pumpgrok.supervisor",
)
GUARDED_MODULES = (
    "pumpgrok.execution.paper_adapter",
    "pumpgrok.execution.paper_factory",
    "pumpgrok.execution.entry_hook",
    "pumpgrok.cli",
)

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

SOCKET_ATTRS = frozenset(
    {
        "accept",
        "bind",
        "connect",
        "create_connection",
        "listen",
        "send",
        "sendall",
        "sendto",
        "socket",
        "wrap_bio",
        "wrap_context",
    }
)


def _module_name(path: Path) -> str:
    """Dotted module name for one file under src/pumpgrok."""
    rel = path.relative_to(SRC).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    if not parts:
        return "pumpgrok"
    return "pumpgrok." + ".".join(parts)


def _module_map(root: Path = SRC) -> dict[str, Path]:
    """Every module under root by dotted name."""
    found: dict[str, Path] = {}
    for path in sorted(root.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        found[_module_name(path)] = path
    return found


def _package_of(module: str, path: Path) -> str:
    """Containing package for relative import resolution."""
    if path.name == "__init__.py":
        return module
    return module.rpartition(".")[0]


def _imports_of(module: str, path: Path) -> set[str]:
    """Absolute module dependencies declared by one file."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError:
        return set()
    package = _package_of(module, path)
    deps: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                deps.add(item.name)
        elif isinstance(node, ast.ImportFrom):
            level = node.level or 0
            base = package
            for _ in range(level - 1):
                base = base.rpartition(".")[0]
            if node.module:
                target = f"{base}.{node.module}" if level else node.module
                deps.add(target)
                # from pkg import child: a child module is an edge; _resolve drops non-modules.
                for item in node.names:
                    if item.name != "*":
                        deps.add(f"{target}.{item.name}")
            elif level:
                for item in node.names:
                    if item.name != "*":
                        deps.add(f"{base}.{item.name}" if base else item.name)
    return deps


def _resolve(dep: str, modules: dict[str, Path]) -> str | None:
    """Known module matching one absolute import, or None when external."""
    if dep in modules:
        return dep
    # from pumpgrok.execution import live names a submodule through its
    # parent; resolve to the submodule when it exists.
    prefix = dep + "."
    candidates = [name for name in modules if name.startswith(prefix)]
    if candidates:
        return sorted(candidates)[0]
    return None


def _ancestors(module: str) -> list[str]:
    """Parent packages, outermost first; importing a module executes each of them."""
    parts = module.split(".")
    return [".".join(parts[:size]) for size in range(1, len(parts))]


def _edges(modules: dict[str, Path]) -> dict[str, set[str]]:
    """Internal import edges between known modules."""
    graph: dict[str, set[str]] = {}
    for module, path in modules.items():
        targets: set[str] = set()
        for dep in _imports_of(module, path):
            resolved = _resolve(dep, modules)
            if resolved is not None and resolved != module:
                targets.add(resolved)
        for ancestor in _ancestors(module):
            if ancestor in modules and ancestor != module:
                targets.add(ancestor)
        graph[module] = targets
    return graph


def _closure(roots: set[str], graph: dict[str, set[str]]) -> dict[str, list[str]]:
    """One witness path per reachable module from the roots."""
    seen: dict[str, list[str]] = {}
    queue: list[tuple[str, list[str]]] = [(root, [root]) for root in sorted(roots)]
    while queue:
        module, trail = queue.pop(0)
        if module in seen:
            continue
        seen[module] = trail
        for target in sorted(graph.get(module, ())):
            if target not in seen:
                queue.append((target, [*trail, target]))
    return seen


def _guarded_roots(modules: dict[str, Path]) -> set[str]:
    """Root modules for the guarded closures."""
    roots = set(GUARDED_MODULES)
    for module in modules:
        if module in GUARDED_PREFIXES or module.startswith(
            tuple(prefix + "." for prefix in GUARDED_PREFIXES)
        ):
            roots.add(module)
    return {root for root in roots if root in modules}


def _stub_references(path: Path) -> list[str]:
    """One entry per LiveAdapterStub name use in the file."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == QUARANTINE_SYMBOL:
            found.append(f"{path}:{node.lineno}: names {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr == QUARANTINE_SYMBOL:
            found.append(f"{path}:{node.lineno}: names {node.attr}")
    return found


def _network_references(path: Path) -> list[str]:
    """One entry per network client import or socket open in a live file."""
    try:
        rel = path.relative_to(SRC).as_posix()
    except ValueError:
        rel = path.name
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                root = item.name.split(".")[0]
                if root in NETWORK_ROOTS and not (root == "solders" and rel == TX_BUILDER_MODULE):
                    found.append(f"{rel}:{node.lineno}: imports {item.name}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            root = module.split(".")[0]
            if root in NETWORK_ROOTS and not (root == "solders" and rel == TX_BUILDER_MODULE):
                found.append(f"{rel}:{node.lineno}: from {module} import ...")
        elif isinstance(node, ast.Attribute) and node.attr in SOCKET_ATTRS:
            value = node.value
            if isinstance(value, ast.Name) and value.id in ("socket", "ssl"):
                found.append(f"{rel}:{node.lineno}: opens {value.id}.{node.attr}")
    return found


def _live_files() -> list[Path]:
    return sorted(path for path in LIVE_DIR.rglob("*.py") if "__pycache__" not in path.parts)


def test_guarded_closures_never_reach_live_adapter() -> None:
    """LIV-01: no guarded root gains a transitive path to the live adapter."""
    modules = _module_map()
    assert modules, "no modules found under src/pumpgrok"
    assert QUARANTINE_MODULE in modules, "quarantined adapter module is missing"
    assert GATE_MODULE in modules, "gate module is missing"
    roots = _guarded_roots(modules)
    assert roots == set(GUARDED_MODULES) | {
        module
        for module in modules
        if module in GUARDED_PREFIXES
        or module.startswith(tuple(prefix + "." for prefix in GUARDED_PREFIXES))
    }
    graph = _edges(modules)
    seen = _closure(roots, graph)
    assert QUARANTINE_MODULE not in seen, " -> ".join(
        seen.get(QUARANTINE_MODULE, [QUARANTINE_MODULE])
    )
    offenders = []
    for module in sorted(seen):
        offenders.extend(_stub_references(modules[module]))
    assert offenders == []


def test_gate_module_stays_reachable_but_adapter_free() -> None:
    """G-02: the gate is a legitimate reader dependency, the adapter is not."""
    modules = _module_map()
    graph = _edges(modules)
    cli_seen = _closure({"pumpgrok.cli"}, graph)
    assert GATE_MODULE in cli_seen
    assert QUARANTINE_MODULE not in cli_seen


def test_live_package_holds_no_network_client() -> None:
    """D-04: no module under execution/live/ imports a client or opens a socket,
    except the registry-resolved signer client (LIV-08): the segregated desk
    signer speaks loopback IPC only, and test_signer_isolation pins that.
    One further owner-approved exemption (INV-S-01 amendment, 2026-11-29):
    tx_builder.py may import solders for offline transaction decoding; the
    ban on actual network clients there is unchanged."""
    assert LIVE_DIR.is_dir()
    offenders = []
    for path in _live_files():
        if path.name == "signer_client.py":
            continue
        offenders.extend(_network_references(path))
    assert offenders == []


def test_gate_reaches_registry_not_adapter() -> None:
    """LIV-06: the gate consults the closed registry, never the adapter."""
    modules = _module_map()
    graph = _edges(modules)
    gate_seen = _closure({GATE_MODULE}, graph)
    assert REGISTRY_MODULE in gate_seen
    assert QUARANTINE_MODULE not in gate_seen


def test_registry_never_reaches_live_adapter() -> None:
    """LIV-06: the registry names the signer without importing the adapter."""
    modules = _module_map()
    assert REGISTRY_MODULE in modules, "closed registry module is missing"
    graph = _edges(modules)
    seen = _closure({REGISTRY_MODULE}, graph)
    assert QUARANTINE_MODULE not in seen, " -> ".join(
        seen.get(QUARANTINE_MODULE, [QUARANTINE_MODULE])
    )
    offenders = []
    for module in sorted(seen):
        offenders.extend(_stub_references(modules[module]))
    assert offenders == []


IMPORT_PROBES: list[tuple[str, bool]] = [
    ("import pumpgrok.execution.live.live_adapter\n", True),
    ("from pumpgrok.execution.live.live_adapter import LiveAdapterStub\n", True),
    ("from pumpgrok.execution.live import live_adapter as adapter\n", True),
    ("from pumpgrok.execution.live.live_gate import LiveGate\n", False),
    ("from pumpgrok.backtest.evaluate import CandidateParams\n", False),
]

SYMBOL_PROBES: list[tuple[str, bool]] = [
    ("adapter = LiveAdapterStub()\n", True),
    ("gate = LiveGate()\n", False),
    ("live_adapter_note = 'LiveAdapterStub'\n", False),
    ("adapter = build_live_adapter(gate=gate, now=now)\n", False),
]

NETWORK_PROBES: list[tuple[str, bool]] = [
    ("import socket\n", True),
    ("from urllib import request\n", True),
    ("x = socket.socket()\n", True),
    ("import json\n", False),
    ("import sqlite3\n", False),
]


@pytest.mark.parametrize(("source", "flagged"), IMPORT_PROBES)
def test_import_probe_resolves_to_quarantine(tmp_path: Path, source: str, flagged: bool) -> None:
    """Import extraction resolves adapter imports, not gate or backtest imports."""
    package = tmp_path / "mod.py"
    package.write_text(source, encoding="utf-8")
    modules = {
        "pumpgrok.execution.live": package,
        "pumpgrok.execution.live.live_adapter": package,
    }
    deps = _imports_of("pumpgrok.guard", package)
    hits = {dep for dep in deps if _resolve(dep, modules) == QUARANTINE_MODULE}
    assert bool(hits) is flagged, deps


@pytest.mark.parametrize(("source", "flagged"), SYMBOL_PROBES)
def test_symbol_probe_is_classified(tmp_path: Path, source: str, flagged: bool) -> None:
    """The symbol scan flags LiveAdapterStub uses, not strings or other names."""
    package = tmp_path / "mod.py"
    package.write_text(source, encoding="utf-8")
    assert bool(_stub_references(package)) is flagged


@pytest.mark.parametrize(("source", "flagged"), NETWORK_PROBES)
def test_network_probe_is_classified(tmp_path: Path, source: str, flagged: bool) -> None:
    """The network scan flags client imports and socket opens, not stdlib IO."""
    package = tmp_path / "live_probe.py"
    package.write_text(source, encoding="utf-8")
    assert bool(_network_references(package)) is flagged


def test_guard_follows_parent_package_init() -> None:
    """LIV-01 fidelity: importing a.b.c executes a/__init__.py and a/b/__init__.py."""
    modules = _module_map()
    graph = _edges(modules)
    assert GATE_PACKAGE in graph[GATE_MODULE], (
        "live_gate has no edge to its parent package execution/live/__init__.py"
    )
    seen = _closure({CLI_ROOT}, graph)
    assert GATE_PACKAGE in seen, "pumpgrok.cli closure omits the parent package __init__"


def _function_level_imports(path: Path) -> set[str]:
    """Absolute import targets declared inside function bodies (the lazy dispatch surface)."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    targets: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for child in ast.walk(node):
                if isinstance(child, ast.Import):
                    targets.update(item.name for item in child.names)
                elif isinstance(child, ast.ImportFrom) and child.level == 0 and child.module:
                    targets.add(child.module)
    return targets


def test_lazy_live_targets_are_factory_only() -> None:
    """LIV-13: the only lazy live target reachable from pumpgrok.execution is the factory."""
    lazy = _function_level_imports(SRC / "execution" / "__init__.py")
    live_targets = {
        name for name in lazy if name == LAZY_FACTORY_MODULE or name.startswith(GATE_PACKAGE + ".")
    }
    assert live_targets <= {LAZY_FACTORY_MODULE}, sorted(live_targets)
    modules = _module_map()
    for target in live_targets:
        assert _resolve(target, modules) != QUARANTINE_MODULE, target


def test_factory_import_does_not_resolve_to_quarantine(tmp_path: Path) -> None:
    """LIV-13: resolving the factory through imports is not resolving the quarantined adapter."""
    package = tmp_path / "mod.py"
    package.write_text(
        "from pumpgrok.execution.live_factory import build_live_adapter\n",
        encoding="utf-8",
    )
    modules = {
        "pumpgrok.execution.live": package,
        "pumpgrok.execution.live.live_adapter": package,
        "pumpgrok.execution.live_factory": package,
    }
    deps = _imports_of("pumpgrok.guard", package)
    assert LAZY_FACTORY_MODULE in deps
    assert all(_resolve(dep, modules) != QUARANTINE_MODULE for dep in deps), deps


def test_live_factory_never_reaches_adapter_or_network() -> None:
    """LIV-13: the factory resolves through the registry; it never names the stub or a client."""
    factory = SRC / "execution" / "live_factory.py"
    if not factory.is_file():
        pytest.skip("live factory is SNIPER-owned and absent on this checkout")
    assert _stub_references(factory) == []
    assert _network_references(factory) == []
    modules = _module_map()
    assert LAZY_FACTORY_MODULE in modules
    seen = _closure({LAZY_FACTORY_MODULE}, _edges(modules))
    assert QUARANTINE_MODULE not in seen, " -> ".join(
        seen.get(QUARANTINE_MODULE, [QUARANTINE_MODULE])
    )
