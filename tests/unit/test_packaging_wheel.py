"""The built wheel: files, entry point, metadata, and a clean install that serves the dashboard (demo-mode task 7).

Marked `slow`. Skipped with a reason when `setuptools` or `wheel` is missing or when CHIMERICMESH_SKIP_BENCH=1.
Files that later demo-mode tasks add (`catalog/demo_apps.json`, `demo/apps/orders_api.py`) are checked by those tasks.
"""
from __future__ import annotations
import importlib.util
import os
import socket
import subprocess
import sys
import time
import urllib.request
import venv
import zipfile
from email.parser import Parser
from pathlib import Path
import pytest
import chimericmesh
ROOT = Path(__file__).resolve().parents[2]
REPO = "https://github.com/HarshitDhaduk/chimericmesh"
def _skip_reason() -> str | None:
    if os.environ.get("CHIMERICMESH_SKIP_BENCH") == "1":
        return "CHIMERICMESH_SKIP_BENCH=1"
    for name in ("setuptools", "wheel"):
        if importlib.util.find_spec(name) is None:
            return f"{name} is not installed in this environment"
    return None
pytestmark = [pytest.mark.slow, pytest.mark.skipif(_skip_reason() is not None, reason=_skip_reason() or "")]
@pytest.fixture(scope="module")
def wheel(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("wheel")
    work = tmp_path_factory.mktemp("src")
    import shutil
    shutil.copytree(ROOT / "src", work / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    for name in ("pyproject.toml", "README.md", "LICENSE"):
        shutil.copy(ROOT / name, work / name)
    proc = subprocess.run([sys.executable, "-m", "pip", "wheel", ".", "--no-deps", "--no-build-isolation", "-w", str(out)],
                          cwd=work, capture_output=True, text=True, timeout=600)
    assert proc.returncode == 0, proc.stdout[-1500:] + proc.stderr[-1500:]
    return next(out.glob("chimericmesh-*.whl"))
def test_wheel_name_carries_the_version(wheel):
    assert wheel.name.startswith(f"chimericmesh-{chimericmesh.__version__}-")
def test_wheel_contains_the_dashboard_catalog_and_entry_point(wheel):
    with zipfile.ZipFile(wheel) as z:
        names = set(z.namelist())
        assert "chimericmesh/web/index.html" in names
        assert "chimericmesh/catalog/legacy_apps.json" in names
        assert "chimericmesh/__main__.py" in names
        for app in ("__init__", "__main__", "common", "orders_api", "spooler", "mail_bridge"):
            assert f"chimericmesh/demo/apps/{app}.py" in names
        assert "chimericmesh/demo/scenario.py" in names
        assert "chimericmesh/demo/engine.py" in names
        assert "chimericmesh/catalog/demo_apps.json" in names
        entry = next(n for n in names if n.endswith(".dist-info/entry_points.txt"))
        text = z.read(entry).decode()
        assert "[console_scripts]" in text and "chimericmesh = chimericmesh.__main__:main" in text
        assert not any(n.startswith(("tests/", "chimericmesh/tests/")) for n in names)
def test_wheel_metadata_fields(wheel):
    with zipfile.ZipFile(wheel) as z:
        meta = Parser().parsestr(z.read(next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))).decode())
    assert meta["Name"] == "chimericmesh" and meta["Version"] == chimericmesh.__version__
    assert meta["Requires-Python"] == ">=3.11"
    assert "MIT" in (meta["License"] or meta["License-Expression"] or "")
    assert "Harshit Dhaduk" in (meta["Author"] or meta["Author-email"] or "")
    assert any(REPO in u for u in meta.get_all("Project-URL") or [])
def _free_ports(n: int) -> list[int]:
    socks = [socket.socket() for _ in range(n)]
    try:
        for s in socks:
            s.bind(("127.0.0.1", 0))
        return [s.getsockname()[1] for s in socks]
    finally:
        for s in socks:
            s.close()
def test_clean_install_runs_version_and_serves_the_dashboard(wheel, tmp_path):
    env_dir = tmp_path / "venv"
    venv.EnvBuilder(system_site_packages=True, with_pip=True).create(env_dir)
    scripts = env_dir / ("Scripts" if os.name == "nt" else "bin")
    py = scripts / ("python.exe" if os.name == "nt" else "python")
    done = subprocess.run([str(py), "-m", "pip", "install", "--no-deps", "--no-index", str(wheel)],
                          capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr[-1500:]
    exe = scripts / ("chimericmesh.exe" if os.name == "nt" else "chimericmesh")
    version = subprocess.run([str(exe), "--version"], capture_output=True, text=True, timeout=60)
    assert version.stdout == f"chimericmesh {chimericmesh.__version__}\n" and version.returncode == 0
    http, syslog_udp, syslog_tcp, irc, telnet = _free_ports(5)
    env = dict(os.environ, CHIMERICMESH_HTTP_PORT=str(http), CHIMERICMESH_SYSLOG_PORT=str(syslog_udp),
               CHIMERICMESH_SYSLOG_TCP_PORT=str(syslog_tcp), CHIMERICMESH_IRC_PORT=str(irc),
               CHIMERICMESH_TELNET_PORT=str(telnet), CHIMERICMESH_HOME=str(tmp_path / "home"),
               CHIMERICMESH_DB=str(tmp_path / "m.db"))
    env.pop("PYTHONPATH", None)
    proc = subprocess.Popen([str(exe)], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        body = ""
        for _ in range(60):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{http}/", timeout=2) as r:
                    assert r.status == 200
                    body = r.read().decode()
                    break
            except OSError:
                time.sleep(0.5)
        assert "<html" in body.lower() and 'id="selftest"' in body
    finally:
        proc.terminate()
        try:
            out, _ = proc.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, _ = proc.communicate()
    assert f"ChimericMesh is running at http://127.0.0.1:{http}" in out
