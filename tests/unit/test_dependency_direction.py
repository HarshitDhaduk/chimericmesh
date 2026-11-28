"""Table-driven dependency-direction test (capability map, "Dependency direction").

Every ``.py`` file under ``src/chimericmesh/`` must have a group; its imports (including those
under ``TYPE_CHECKING``) must be allowed by the "may import" table; ``core`` and ``store`` import no
third-party package; ``httpx`` is imported only by ``wiring`` files.

Follow-ups for the next map revision (the store design resolves them, the map still has the old text):
- the map's file-to-group table lacks ``notify.py``, ``replay.py``, ``replay_irc.py``, the root
  ``__init__.py`` and package ``__init__.py`` files; the table below is the complete assignment.
- B10 / ``auto-approval`` R4.8 list the reserved ``decided_by`` prefixes more widely than the store
  design (``rule:``, ``rule-``, ``withdrawn:``, ``expired:``, ``expired-``).
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

PKG = "chimericmesh"
SRC = Path(__file__).resolve().parents[2] / "src" / PKG

# Exact file (relative to src/chimericmesh, posix) or directory prefix ending in "/" -> group.
FILE_GROUPS: dict[str, str] = {
    "__init__.py": "core",
    "events.py": "core",
    "diagnostics.py": "core",
    "parsers/": "core",
    "store/": "store",
    "fsperms.py": "store",
    "services/": "services",
    "connectors/": "connectors",
    "discovery/": "discovery",
    "mute/": "mute",
    "demo/scenario.py": "demo-scenario",
    "demo/hub.py": "wiring",
    "demo/apps/": "demo-apps",
    "demo/": "demo",
    "approvals/": "auto-approval",
    "agent/": "agent-loop",
    "web/__init__.py": "dashboard",
    "web/sse.py": "dashboard",
    "web/feed.py": "dashboard",
    "web/stream.py": "dashboard",
    "notify.py": "wiring",
    "replay.py": "wiring",
    "replay_irc.py": "wiring",
    "hub.py": "wiring",
    "api.py": "wiring",
    "commands.py": "wiring",
    "listeners.py": "wiring",
    "mcp_server.py": "wiring",
    "__main__.py": "wiring",
}

ALL_GROUPS = [
    "core", "store", "services", "connectors", "discovery", "mute", "demo-scenario", "demo-apps", "demo",
    "auto-approval", "agent-loop", "dashboard", "wiring",
]

# A group may always import itself.
MAY_IMPORT: dict[str, set[str]] = {
    "core": {"core"},
    "store": {"core", "store"},
    "services": {"core", "store", "services"},
    "connectors": {"core", "store", "services", "connectors"},
    "discovery": {"core", "store", "services", "discovery"},
    "mute": {"core", "store", "services", "mute"},
    "demo-scenario": {"demo-scenario"},
    "demo-apps": {"demo-apps", "demo-scenario"},
    "demo": {"core", "store", "services", "discovery", "mute", "demo", "demo-scenario"},
    "auto-approval": {"core", "store", "services", "auto-approval"},
    "agent-loop": {"core", "store", "services", "auto-approval", "agent-loop"},
    "dashboard": {"core", "dashboard"},
    "wiring": set(ALL_GROUPS),
}

THIRD_PARTY_ALLOWED_GROUPS = {"wiring"}

# Per-file allow-list (services, task 1.3): only the HTTP layer of a module may import the web stack.
THIRD_PARTY_FILES: dict[str, set[str]] = {
    "services/deps.py": {"fastapi", "starlette", "pydantic"},
    "services/routes.py": {"fastapi", "starlette", "pydantic"},
    "discovery/routes.py": {"fastapi", "starlette", "pydantic"},
    "mute/routes.py": {"fastapi", "starlette", "pydantic"},
    "demo/routes.py": {"fastapi", "starlette"},
    "approvals/routes.py": {"fastapi", "starlette", "pydantic"},
    "agent/routes.py": {"fastapi", "starlette", "pydantic"},
    "web/stream.py": {"fastapi", "starlette"},
}


def group_of(rel: str) -> str | None:
    if rel in FILE_GROUPS:
        return FILE_GROUPS[rel]
    for key, group in FILE_GROUPS.items():
        if key.endswith("/") and rel.startswith(key):
            return group
    return None


def _module_rel(parts: list[str]) -> str:
    """Map a dotted chimericmesh module (without the package name) to a file path for group lookup."""
    if not parts:
        return "__init__.py"
    candidate = "/".join(parts) + ".py"
    if (SRC / candidate).exists():
        return candidate
    if (SRC / "/".join(parts)).is_dir():
        return "/".join(parts) + "/__init__.py"
    # an attribute imported from a package or module: use the longest existing prefix
    return _module_rel(parts[:-1]) if len(parts) > 1 else "__init__.py"


def imports_of(path: Path) -> list[tuple[str, list[str] | None]]:
    """Return (top-level name, chimericmesh module parts or None) for every import in the file."""
    rel_parts = list(path.relative_to(SRC).with_suffix("").parts)
    package_parts = rel_parts[:-1]  # the package the file lives in (an __init__ lives in its own package)
    found: list[tuple[str, list[str] | None]] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                if parts[0] == PKG:
                    found.append((PKG, parts[1:]))
                else:
                    found.append((parts[0], None))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package_parts[: len(package_parts) - (node.level - 1)]
                mod = base + (node.module.split(".") if node.module else [])
                if node.module is None:
                    for alias in node.names:
                        found.append((PKG, mod + [alias.name]))
                else:
                    found.append((PKG, mod))
            else:
                parts = (node.module or "").split(".")
                if parts[0] == PKG:
                    if len(parts) == 1:
                        for alias in node.names:
                            found.append((PKG, [alias.name]))
                    else:
                        found.append((PKG, parts[1:]))
                else:
                    found.append((parts[0], None))
    return found


def all_files() -> list[Path]:
    return sorted(p for p in SRC.rglob("*.py") if "__pycache__" not in p.parts)


def test_every_file_has_a_group():
    missing = [p.relative_to(SRC).as_posix() for p in all_files() if group_of(p.relative_to(SRC).as_posix()) is None]
    assert not missing, f"add these files to FILE_GROUPS: {missing}"


def test_imports_follow_the_table():
    problems: list[str] = []
    for path in all_files():
        rel = path.relative_to(SRC).as_posix()
        group = group_of(rel)
        if group is None:
            continue
        allowed = MAY_IMPORT[group]
        for top, parts in imports_of(path):
            if top != PKG or parts is None:
                continue
            target = group_of(_module_rel(parts))
            if target is None:
                problems.append(f"{rel}: import of unknown module {PKG}.{'.'.join(parts)}")
            elif target not in allowed:
                problems.append(f"{rel} ({group}) imports {PKG}.{'.'.join(parts)} ({target})")
    assert not problems, "\n".join(problems)


def test_third_party_imports_only_in_wiring():
    stdlib = set(sys.stdlib_module_names)
    problems: list[str] = []
    for path in all_files():
        rel = path.relative_to(SRC).as_posix()
        group = group_of(rel)
        if group in THIRD_PARTY_ALLOWED_GROUPS:
            continue
        allowed_here = THIRD_PARTY_FILES.get(rel, set())
        for top, parts in imports_of(path):
            if top != PKG and top not in stdlib and top not in allowed_here:
                problems.append(f"{rel} ({group}) imports third-party {top}")
    assert not problems, "\n".join(problems)


def test_httpx_only_in_wiring_files():
    for path in all_files():
        rel = path.relative_to(SRC).as_posix()
        if any(top == "httpx" for top, _ in imports_of(path)):
            assert group_of(rel) == "wiring", rel


def test_root_init_imports_nothing_from_the_package():
    root = SRC / "__init__.py"
    assert [t for t, _ in imports_of(root) if t == PKG] == []


def test_no_group_other_than_wiring_imports_wiring_modules():
    wiring_modules = {"hub", "api", "commands", "listeners", "mcp_server"}
    for path in all_files():
        rel = path.relative_to(SRC).as_posix()
        if group_of(rel) == "wiring":
            continue
        for top, parts in imports_of(path):
            if top == PKG and parts and parts[0] in wiring_modules:
                pytest.fail(f"{rel} imports {parts[0]}")


def test_checker_detects_violations(tmp_path, monkeypatch):
    """The scanner itself: a store file importing hub, a core file importing httpx, TYPE_CHECKING counts."""
    pkg = tmp_path / PKG
    (pkg / "store").mkdir(parents=True)
    (pkg / "hub.py").write_text("")
    bad = pkg / "store" / "x.py"
    bad.write_text(
        "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from chimericmesh.hub import Hub\n"
        "import httpx\nfrom .. import hub\n"
    )
    monkeypatch.setitem(globals(), "SRC", pkg)
    found = imports_of(bad)
    assert (PKG, ["hub"]) in found
    assert ("httpx", None) in found
    assert group_of(_module_rel(["hub"])) == "wiring"


def test_services_init_loads_no_web_layer():
    init = SRC / "services" / "__init__.py"
    imported = {".".join(parts) for top, parts in imports_of(init) if top == PKG and parts}
    assert not [m for m in imported if m.endswith(("services.deps", "services.routes"))]
    text = init.read_text(encoding="utf-8")
    assert "from .deps" not in text and "from .routes" not in text
    assert "import deps" not in text and "import routes" not in text


def _violations(root: Path) -> list[str]:
    """The scanner of this file, run on another tree (its logic with SRC swapped)."""
    global SRC
    saved = SRC
    SRC = root
    try:
        stdlib = set(sys.stdlib_module_names)
        out: list[str] = []
        for path in all_files():
            rel = path.relative_to(SRC).as_posix()
            group = group_of(rel)
            for top, parts in imports_of(path):
                if top == PKG and parts is not None:
                    target = group_of(_module_rel(parts))
                    if target is not None and target not in MAY_IMPORT[group]:
                        out.append(f"{rel} imports {'.'.join(parts)} ({target})")
                elif (top != PKG and top not in stdlib and group not in THIRD_PARTY_ALLOWED_GROUPS
                      and top not in THIRD_PARTY_FILES.get(rel, set())):
                    out.append(f"{rel} imports third-party {top}")
        return out
    finally:
        SRC = saved


@pytest.mark.parametrize(
    "line",
    [
        "from chimericmesh.hub import Hub",
        "import chimericmesh.connectors",
        "from chimericmesh import approvals",
        "import httpx",
        "import fastapi",
    ],
)
def test_services_file_with_forbidden_import_fails_the_scan(tmp_path, monkeypatch, line):
    pkg = tmp_path / PKG
    (pkg / "services").mkdir(parents=True)
    (pkg / "store").mkdir()
    (pkg / "store" / "__init__.py").write_text("")
    for name in ("hub.py", "connectors.py", "approvals.py"):
        (pkg / name).write_text("")
    monkeypatch.setitem(FILE_GROUPS, "connectors.py", "connectors")
    monkeypatch.setitem(FILE_GROUPS, "approvals.py", "auto-approval")
    (pkg / "services" / "x.py").write_text(line + "\n")
    assert _violations(pkg), line
    (pkg / "services" / "x.py").write_text("import os\nfrom chimericmesh.store import Store\n")
    assert _violations(pkg) == []
    # the web stack is allowed in services/routes.py only
    (pkg / "services" / "routes.py").write_text("import fastapi\n")
    assert _violations(pkg) == []
    (pkg / "services" / "asgi.py").write_text("import starlette\n")
    assert _violations(pkg) == ["services/asgi.py imports third-party starlette"]


# ---- connectors rules (connectors task 2.1, review M1) -------------------------------------------

CONNECTOR_OS_FILES = {"connectors/tailread.py", "connectors/tailer.py"}
CONNECTOR_SOCKET_FILES = {"connectors/manager.py"}
CONNECTOR_FORBIDDEN = {
    "fastapi", "starlette", "pydantic", "httpx", "urllib", "http", "smtplib", "ftplib", "subprocess",
}
PARSER_FORBIDDEN = {"os", "socket"}
SERVICES_WEB_MODULES = {"deps", "routes"}


def _file_rule_violations(root: Path) -> list[str]:
    """Per-file rules of the connectors module, run on any tree (``root`` replaces ``SRC``)."""
    global SRC
    saved = SRC
    SRC = root
    try:
        out: list[str] = []
        for path in all_files():
            rel = path.relative_to(SRC).as_posix()
            tops = {top for top, _ in imports_of(path)}
            if rel.startswith("connectors/"):
                bad = (tops & CONNECTOR_FORBIDDEN)
                if "socket" in tops and rel not in CONNECTOR_SOCKET_FILES:
                    bad.add("socket")
                if "os" in tops and rel not in CONNECTOR_OS_FILES:
                    bad.add("os")
                out += [f"{rel} imports {name}" for name in sorted(bad)]
                for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                    if isinstance(node, ast.ImportFrom):
                        mod = (node.module or "").split(".")
                        if mod[-1:] == ["services"]:
                            out += [f"{rel} imports services.{a.name}" for a in node.names
                                    if a.name in SERVICES_WEB_MODULES]
                        elif mod[-2:-1] == ["services"] and mod[-1] in SERVICES_WEB_MODULES:
                            out.append(f"{rel} imports services.{mod[-1]}")
                    elif isinstance(node, ast.Import):
                        out += [f"{rel} imports {a.name}" for a in node.names
                                if a.name.split(".")[-2:-1] == ["services"]
                                and a.name.split(".")[-1] in SERVICES_WEB_MODULES]
            elif rel.startswith("parsers/"):
                out += [f"{rel} imports {name}" for name in sorted(tops & PARSER_FORBIDDEN)]
        return out
    finally:
        SRC = saved


def test_connectors_per_file_rules_hold_on_the_tree():
    assert _file_rule_violations(SRC) == []


def test_connectors_package_has_a_group_row():
    assert group_of("connectors/__init__.py") == "connectors"
    assert group_of("connectors/manager.py") == "connectors"
    assert MAY_IMPORT["connectors"] == {"core", "store", "services", "connectors"}


def _tree(tmp_path: Path, rel: str, text: str, monkeypatch) -> Path:
    pkg = tmp_path / PKG
    for sub in ("connectors", "parsers", "services", "store"):
        (pkg / sub).mkdir(parents=True, exist_ok=True)
        (pkg / sub / "__init__.py").write_text("")
    for name in ("hub.py", "listeners.py", "discovery.py", "approvals.py"):
        (pkg / name).write_text("")
    monkeypatch.setitem(FILE_GROUPS, "discovery.py", "discovery")
    monkeypatch.setitem(FILE_GROUPS, "approvals.py", "auto-approval")
    (pkg / rel).write_text(text)
    return pkg


@pytest.mark.parametrize(
    "line",
    [
        "import chimericmesh.hub",
        "from chimericmesh import listeners",
        "import chimericmesh.discovery",
        "import chimericmesh.approvals",
        "import httpx",
        "import subprocess",
        "import urllib.request",
        "import socket",
        "import os",
        "from chimericmesh.services import routes",
        "from chimericmesh.services.deps import x",
    ],
)
def test_connectors_file_with_forbidden_import_fails_the_scan(tmp_path, monkeypatch, line):
    pkg = _tree(tmp_path, "connectors/x.py", line + "\n", monkeypatch)
    assert _violations(pkg) + _file_rule_violations(pkg), line


def test_connectors_allowed_files_pass_the_scan(tmp_path, monkeypatch):
    pkg = _tree(tmp_path, "connectors/manager.py", "import socket\nfrom chimericmesh.services import registry\n",
                monkeypatch)
    (pkg / "services" / "registry.py").write_text("")
    (pkg / "connectors" / "tailread.py").write_text("import os\nimport asyncio\nfrom chimericmesh.store import x\n")
    (pkg / "connectors" / "__init__.py").write_text("from .manager import ConnectorManager\n")
    assert _violations(pkg) + _file_rule_violations(pkg) == []


def test_parser_file_importing_os_fails_the_scan(tmp_path, monkeypatch):
    pkg = _tree(tmp_path, "parsers/x.py", "import os\n", monkeypatch)
    assert _file_rule_violations(pkg) == ["parsers/x.py imports os"]
    (pkg / "parsers" / "x.py").write_text("import re\n")
    assert _file_rule_violations(pkg) == []

# ---- discovery rules (discovery task 1.2, review M1) ---------------------------------------------
DISCOVERY_SUBPROCESS_FILES = {"discovery/runner.py"}
DISCOVERY_OS_FILES = {"discovery/probe.py", "discovery/runner.py"}
DISCOVERY_WEB_FILES = {"discovery/routes.py"}
DISCOVERY_NETWORK = {"socket", "ssl", "http", "urllib", "httpx", "ftplib", "smtplib", "telnetlib", "xmlrpc"}
DISCOVERY_WEB = {"fastapi", "starlette", "pydantic"}


def _discovery_rule_violations(root: Path) -> list[str]:
    global SRC
    saved = SRC
    SRC = root
    try:
        out: list[str] = []
        for path in all_files():
            rel = path.relative_to(SRC).as_posix()
            if not rel.startswith("discovery/"):
                continue
            tops = {top for top, _ in imports_of(path)}
            bad = tops & DISCOVERY_NETWORK
            if "subprocess" in tops and rel not in DISCOVERY_SUBPROCESS_FILES:
                bad.add("subprocess")
            if "os" in tops and rel not in DISCOVERY_OS_FILES:
                bad.add("os")
            if tops & DISCOVERY_WEB and rel not in DISCOVERY_WEB_FILES:
                bad |= tops & DISCOVERY_WEB
            out += [f"{rel} imports {name}" for name in sorted(bad)]
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom):
                    mod = (node.module or "").split(".")
                    if mod[-1:] == ["services"]:
                        out += [f"{rel} imports services.{a.name}" for a in node.names
                                if a.name in SERVICES_WEB_MODULES]
                    elif mod[-2:-1] == ["services"] and mod[-1] in SERVICES_WEB_MODULES:
                        out.append(f"{rel} imports services.{mod[-1]}")
                elif isinstance(node, ast.Import):
                    out += [f"{rel} imports {a.name}" for a in node.names
                            if a.name.split(".")[-2:-1] == ["services"]
                            and a.name.split(".")[-1] in SERVICES_WEB_MODULES]
        return out
    finally:
        SRC = saved


def test_discovery_per_file_rules_hold_on_the_tree():
    assert _discovery_rule_violations(SRC) == []


def test_discovery_package_has_a_group_row_and_data_only_catalog():
    assert group_of("discovery/__init__.py") == "discovery"
    assert group_of("discovery/runner.py") == "discovery"
    assert MAY_IMPORT["discovery"] == {"core", "store", "services", "discovery"}
    catalog = SRC / "catalog"
    if catalog.exists():
        assert not list(catalog.rglob("*.py"))
        assert not (catalog / "__init__.py").exists()


def _dtree(tmp_path: Path, rel: str, text: str) -> Path:
    pkg = tmp_path / PKG
    for sub in ("discovery", "services", "store", "connectors"):
        (pkg / sub).mkdir(parents=True, exist_ok=True)
        (pkg / sub / "__init__.py").write_text("")
    for name in ("hub.py", "api.py"):
        (pkg / name).write_text("")
    (pkg / "services" / "deps.py").write_text("")
    (pkg / rel).write_text(text)
    return pkg


@pytest.mark.parametrize(
    "rel,line",
    [
        ("discovery/match.py", "import subprocess"),
        ("discovery/match.py", "import os"),
        ("discovery/collect.py", "import socket"),
        ("discovery/collect.py", "import urllib.request"),
        ("discovery/manager.py", "import fastapi"),
        ("discovery/manager.py", "import pydantic"),
        ("discovery/manager.py", "from chimericmesh.services import deps"),
        ("discovery/manager.py", "from chimericmesh.services.deps import x"),
        ("discovery/manager.py", "from chimericmesh.hub import Hub"),
        ("discovery/manager.py", "import chimericmesh.connectors"),
        ("discovery/manager.py", "import httpx"),
    ],
)
def test_discovery_file_with_forbidden_import_fails_the_scan(tmp_path, rel, line):
    pkg = _dtree(tmp_path, rel, line + "\n")
    assert _violations(pkg) + _discovery_rule_violations(pkg), (rel, line)


def test_discovery_allowed_files_pass_the_scan(tmp_path):
    pkg = _dtree(tmp_path, "discovery/runner.py", "import subprocess\nimport os\n")
    (pkg / "discovery" / "probe.py").write_text("import os\n")
    (pkg / "discovery" / "routes.py").write_text("import fastapi\nimport pydantic\n")
    (pkg / "discovery" / "accept.py").write_text("from chimericmesh.services.models import X\n")
    assert _violations(pkg) + _discovery_rule_violations(pkg) == []


# ---- auto-approval rows (auto-approval task 1.1) -------------------------------------------------
def test_approvals_package_has_a_group_row():
    assert group_of("approvals/__init__.py") == "auto-approval"
    assert group_of("approvals/manager.py") == "auto-approval"
    assert MAY_IMPORT["auto-approval"] == {"core", "store", "services", "auto-approval"}
    assert THIRD_PARTY_FILES["approvals/routes.py"] == {"fastapi", "starlette", "pydantic"}


def test_approvals_init_loads_no_web_layer():
    init = SRC / "approvals" / "__init__.py"
    imported = {".".join(parts) for top, parts in imports_of(init) if top == PKG and parts}
    assert not [m for m in imported if m.endswith("approvals.routes")]
    assert not [top for top, _ in imports_of(init) if top in {"fastapi", "starlette", "pydantic"}]
    text = init.read_text(encoding="utf-8")
    assert "from .routes" not in text and "import routes" not in text


def test_approvals_files_only_import_web_stack_in_routes():
    for path in all_files():
        rel = path.relative_to(SRC).as_posix()
        if rel.startswith("approvals/") and rel != "approvals/routes.py":
            tops = {top for top, _ in imports_of(path)}
            assert not tops & {"fastapi", "starlette", "pydantic"}, rel

# ---- agent-loop rows (agent-loop task 1.1, review M2) --------------------------------------------
AGENT_WEB = {"fastapi", "starlette", "pydantic"}
AGENT_APPROVALS_OK = {"scope", "models"}
AGENT_SERVICES_FORBIDDEN = {"deps", "routes"}
AGENT_FORBIDDEN_MODULES = {"hub", "api", "commands", "listeners", "mcp_server", "connectors", "discovery"}


def _agent_import_pairs(node: ast.AST) -> list[tuple[str, str | None]]:
    """(first, second) component below the package for one import node of an ``agent/*`` file."""
    pairs: list[tuple[str, str | None]] = []
    if isinstance(node, ast.ImportFrom):
        if node.level:        # a file of agent/ lives in the package chimericmesh.agent
            base = [PKG, "agent"][: 2 - (node.level - 1)]
            parts = base + ((node.module or "").split(".") if node.module else [])
        else:
            parts = (node.module or "").split(".")
        if parts[0] != PKG:
            return pairs
        rest = parts[1:]
        if not rest:
            return [(a.name, None) for a in node.names]
        if len(rest) == 1:
            return [(rest[0], a.name) for a in node.names]
        return [(rest[0], rest[1])]
    if isinstance(node, ast.Import):
        for alias in node.names:
            parts = alias.name.split(".")
            if parts[0] == PKG and len(parts) > 1:
                pairs.append((parts[1], parts[2] if len(parts) > 2 else None))
    return pairs

def _agent_rule_violations(root: Path) -> list[str]:
    """Per-file rules of agent-loop on any tree: the web stack only in routes.py, approvals only through
    ``scope`` and ``models``, services only through its stdlib-only submodules, and no wiring module."""
    global SRC
    saved = SRC
    SRC = root
    try:
        out: list[str] = []
        for path in all_files():
            rel = path.relative_to(SRC).as_posix()
            if not rel.startswith("agent/"):
                continue
            tops = {top for top, _ in imports_of(path)}
            if tops & AGENT_WEB and rel != "agent/routes.py":
                out += [f"{rel} imports {name}" for name in sorted(tops & AGENT_WEB)]
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                for first, second in _agent_import_pairs(node):
                    if first == "approvals" and second not in AGENT_APPROVALS_OK:
                        out.append(f"{rel} imports approvals.{second}")
                    if first == "services" and second in AGENT_SERVICES_FORBIDDEN:
                        out.append(f"{rel} imports services.{second}")
                    if first in AGENT_FORBIDDEN_MODULES:
                        out.append(f"{rel} imports {first}")
        return out
    finally:
        SRC = saved


def test_agent_package_has_a_group_row():
    assert group_of("agent/__init__.py") == "agent-loop"
    assert group_of("agent/routes.py") == "agent-loop"
    assert group_of("agent/service.py") == "agent-loop"
    assert MAY_IMPORT["agent-loop"] == {"core", "store", "services", "auto-approval", "agent-loop"}
    assert THIRD_PARTY_FILES["agent/routes.py"] == {"fastapi", "starlette", "pydantic"}
    assert "agent/service.py" not in THIRD_PARTY_FILES


def test_agent_per_file_rules_hold_on_the_tree():
    assert _agent_rule_violations(SRC) == []


def test_agent_init_loads_no_web_layer():
    init = SRC / "agent" / "__init__.py"
    assert not [top for top, _ in imports_of(init) if top in AGENT_WEB]
    text = init.read_text(encoding="utf-8")
    assert "from .routes" not in text and "import routes" not in text


def _atree(tmp_path: Path, rel: str, text: str) -> Path:
    pkg = tmp_path / PKG
    for sub in ("agent", "services", "store", "approvals", "connectors", "discovery"):
        (pkg / sub).mkdir(parents=True, exist_ok=True)
        (pkg / sub / "__init__.py").write_text("")
    for name in ("hub.py", "api.py", "commands.py", "mcp_server.py", "listeners.py"):
        (pkg / name).write_text("")
    for name in ("deps", "routes", "paths"):
        (pkg / "services" / f"{name}.py").write_text("")
    for name in ("scope", "models", "routes", "manager"):
        (pkg / "approvals" / f"{name}.py").write_text("")
    (pkg / rel).write_text(text)
    return pkg


@pytest.mark.parametrize(
    "rel,line",
    [
        ("agent/feed.py", "from chimericmesh.hub import Hub"),
        ("agent/feed.py", "from chimericmesh import hub"),
        ("agent/feed.py", "import chimericmesh.api"),
        ("agent/feed.py", "import chimericmesh.connectors"),
        ("agent/feed.py", "import chimericmesh.discovery.engine"),
        ("agent/feed.py", "from chimericmesh.services.deps import x"),
        ("agent/feed.py", "from chimericmesh.services import routes"),
        ("agent/feed.py", "from chimericmesh.approvals.routes import x"),
        ("agent/feed.py", "from chimericmesh.approvals.manager import ApprovalManager"),
        ("agent/feed.py", "from chimericmesh.approvals import manager"),
        ("agent/feed.py", "from ..approvals.manager import ApprovalManager"),
        ("agent/feed.py", "from ..approvals import routes"),
        ("agent/feed.py", "from ..services.deps import x"),
        ("agent/feed.py", "from .. import hub"),
        ("agent/feed.py", "from ..hub import Hub"),
        ("agent/feed.py", "import fastapi"),
        ("agent/feed.py", "import pydantic"),
        ("agent/feed.py", "import httpx"),
        ("agent/__init__.py", "import starlette"),
    ],
)
def test_agent_file_with_forbidden_import_fails_the_scan(tmp_path, monkeypatch, line, rel):
    monkeypatch.setitem(FILE_GROUPS, "connectors/", "connectors")
    pkg = _atree(tmp_path, rel, line + "\n")
    assert _violations(pkg) + _agent_rule_violations(pkg), (rel, line)


def test_agent_allowed_files_pass_the_scan(tmp_path):
    pkg = _atree(tmp_path, "agent/routes.py", "import fastapi\nimport pydantic\nimport starlette\n")
    (pkg / "agent" / "verify.py").write_text(
        "import os\nfrom chimericmesh.approvals.scope import check_file\n"
        "from chimericmesh.approvals.models import Rule\nfrom chimericmesh.services.paths import path_in_code_folder\n"
        "from chimericmesh.store.models import Proposal\nfrom chimericmesh import diagnostics\n")
    (pkg / "agent" / "service.py").write_text("from . import limits\nfrom .errors import AgentError\n")
    assert _violations(pkg) + _agent_rule_violations(pkg) == []

# ---- dashboard (web/*.py) rows: dashboard task 1.1 ----
WEB_FILES = {"__init__.py", "sse.py", "feed.py", "stream.py"}
WEB_FORBIDDEN_CALLS = ("socket", "subprocess", "os.system", "time.time", "open(")


def _web_files() -> list[Path]:
    return sorted(p for p in (SRC / "web").glob("*.py"))


def test_web_holds_exactly_the_four_python_files():
    assert {p.name for p in _web_files()} == WEB_FILES
    assert (SRC / "web" / "index.html").is_file()


def test_web_files_are_group_dashboard():
    for name in WEB_FILES:
        assert group_of(f"web/{name}") == "dashboard", name
    assert group_of("web/index.html") is None  # data, not scanned


def test_web_framework_imports_only_in_stream_py():
    for path in _web_files():
        tops = {top for top, _ in imports_of(path)}
        if path.name != "stream.py":
            assert not tops & {"fastapi", "starlette", "pydantic", "httpx"}, path.name


def test_web_files_use_no_socket_process_clock_or_file_calls():
    for path in _web_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        attrs = {f"{n.value.id}.{n.attr}" for n in ast.walk(tree)
                 if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)}
        imported = {top for top, _ in imports_of(path)}
        assert not imported & {"socket", "subprocess"}, path.name
        assert "open" not in names, path.name
        assert not attrs & {"os.system", "time.time"}, path.name
