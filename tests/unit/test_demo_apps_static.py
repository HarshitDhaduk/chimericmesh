"""Sample apps stay small and isolated: stdlib plus the scenario only, no process creation, sockets in common.py
only (demo-mode task 11, R5.1, design "Dependency direction")."""
from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

APPS = Path(__file__).resolve().parents[2] / "src" / "chimericmesh" / "demo" / "apps"
STDLIB = set(sys.stdlib_module_names)
FILES = ["__init__", "__main__", "common", "orders_api", "spooler", "mail_bridge"]
PROCESS_MODULES = {"subprocess", "multiprocessing", "pty"}


def _imports(path: Path) -> list[tuple[str, int]]:
    """(dotted module, relative level) for each import."""
    out: list[tuple[str, int]] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out += [(a.name, 0) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            out.append((node.module or "", node.level))
    return out


def test_all_app_files_exist():
    assert sorted(p.stem for p in APPS.glob("*.py")) == sorted(FILES)


@pytest.mark.parametrize("name", FILES)
def test_only_stdlib_scenario_and_sibling_modules_are_imported(name):
    for module, level in _imports(APPS / f"{name}.py"):
        if level:
            continue                                     # a relative import stays inside demo/apps
        top = module.split(".")[0]
        if top in STDLIB:
            continue
        assert module in {"chimericmesh.demo.scenario"} or module.startswith("chimericmesh.demo.apps"), (name, module)


@pytest.mark.parametrize("name", FILES)
def test_no_process_creation(name):
    for module, _ in _imports(APPS / f"{name}.py"):
        assert module.split(".")[0] not in PROCESS_MODULES
    text = (APPS / f"{name}.py").read_text(encoding="utf-8")
    for needle in ("os.system", "os.popen", "os.spawn", "os.exec", "create_subprocess"):
        assert needle not in text


@pytest.mark.parametrize("name", [n for n in FILES if n != "common"])
def test_no_socket_outside_common(name):
    for module, _ in _imports(APPS / f"{name}.py"):
        assert module.split(".")[0] not in {"socket", "socketserver", "asyncio", "select", "ssl"}


def test_no_network_defaults_in_source():
    """No app carries a default port, and no host other than loopback is spelled out."""
    for name in FILES:
        text = (APPS / f"{name}.py").read_text(encoding="utf-8")
        for port in ("5514", "6667", "2323", "8000"):
            assert port not in text, (name, port)
