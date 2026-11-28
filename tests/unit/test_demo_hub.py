"""The demo hub: ``create_app(demo=...)``, the child entry and the stdin watch (demo-mode task 14.1; R4.2, R4.8, R4.10, R5.4)."""
from __future__ import annotations
import io
import os
import threading
import time
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from demo_helpers import FakeSpawner, make_home
from chimericmesh.api import create_app
from chimericmesh.demo import hub as hub_mod
from chimericmesh.demo.config import DEMO_MARKER, DemoConfig
from chimericmesh.demo.ports import DemoPorts
from chimericmesh.demo.watch import watch_stdin
from chimericmesh.store import Store
from chimericmesh.api import build_registry
PORTS = DemoPorts(41001, 41002, 41003, 41004, 41005)
BASE_UI_KEYS = {"enforce_access", "token_file", "formats", "protocols", "version"}
REAL_DEMO_ROUTES = {("POST", "/api/demo/start"), ("POST", "/api/demo/stop"), ("GET", "/api/demo/status")}
def routes(app) -> set[tuple[str, str]]:
    return {(m, r.path) for r in app.routes for m in (getattr(r, "methods", None) or ())}
def demo_app(tmp_path, return_url="http://127.0.0.1:8000/#/home", spawner=None):
    home = make_home(tmp_path, "chimericmesh-demo-hubtest")
    cfg = DemoConfig(return_url=return_url, home=str(home), ports=PORTS, spawner=spawner or FakeSpawner())
    store = Store.open(":memory:", registry=build_registry())
    return create_app(store=store, start_listeners=False, enforce_access=False, demo=cfg), cfg, store
@pytest.fixture
def real_app(tmp_path):
    store = Store.open(":memory:", registry=build_registry())
    app = create_app(store=store, start_listeners=False)
    yield app
    store.close()
def test_a_normal_app_is_unchanged_apart_from_the_three_real_hub_routes(real_app):
    found = routes(real_app)
    assert REAL_DEMO_ROUTES <= found
    assert ("POST", "/api/demo/exit") not in found
    assert real_app.state.demo is None
    body = TestClient(real_app, base_url="http://127.0.0.1").get("/api/ui-config").json()
    assert set(body) == BASE_UI_KEYS and "demo" not in body and "return_url" not in body
def test_the_real_hub_owns_a_demo_supervisor_and_the_demo_hub_does_not(real_app, tmp_path):
    assert real_app.state.demo_supervisor is not None
    app, _, store = demo_app(tmp_path)
    try:
        assert app.state.demo_supervisor is None
        assert ("POST", "/api/demo/start") not in routes(app) and ("POST", "/api/demo/exit") in routes(app)
    finally:
        store.close()
def test_the_demo_hub_says_demo_true_with_a_checked_return_url(tmp_path):
    app, _, store = demo_app(tmp_path)
    try:
        body = TestClient(app).get("/api/ui-config").json()
        assert body["demo"] is True and body["return_url"] == "http://127.0.0.1:8000/#/home"
        assert body["enforce_access"] is False and body["token_file"] is None
    finally:
        store.close()
@pytest.mark.parametrize("bad", ["http://evil.example/", "javascript:alert(1)", "", "http://user@127.0.0.1/"])
def test_a_bad_return_url_falls_back_to_slash(tmp_path, bad):
    app, _, store = demo_app(tmp_path, return_url=bad)
    try:
        assert TestClient(app).get("/api/ui-config").json()["return_url"] == "/"
    finally:
        store.close()
def test_the_demo_hub_has_no_webhook_and_no_access_lock(tmp_path, monkeypatch):
    monkeypatch.setenv("CHIMERICMESH_WEBHOOK_URL", "http://127.0.0.1:9/should-not-be-used")
    app, _, store = demo_app(tmp_path)
    try:
        assert app.state.hub.webhook_url is None
        assert app.state.access.enforce is False
    finally:
        store.close()
def test_the_demo_hub_loads_the_demo_catalog_and_the_demo_engine(tmp_path):
    app, _, store = demo_app(tmp_path)
    try:
        ids = {entry.app_id for entry in app.state.discovery.load.catalog.entries}
        assert ids == {"demo-orders-api", "demo-spooler", "demo-mail-bridge"}
        assert app.state.discovery.manager._engine.__module__.endswith("demo.engine")
    finally:
        store.close()
def test_a_normal_hub_keeps_the_real_catalog(real_app):
    ids = {entry.app_id for entry in real_app.state.discovery.load.catalog.entries}
    assert "demo-orders-api" not in ids and len(ids) >= 15
# ---- child entry --------------------------------------------------------------------------------------
def good_env(tmp_path) -> dict[str, str]:
    home = make_home(tmp_path, "chimericmesh-demo-child")
    return {"CHIMERICMESH_DEMO": "1", "CHIMERICMESH_HOME": str(home), "CHIMERICMESH_DB": ":memory:",
            "CHIMERICMESH_BIND": "127.0.0.1", "CHIMERICMESH_HTTP_PORT": str(PORTS.http),
            "CHIMERICMESH_SYSLOG_PORT": str(PORTS.syslog), "CHIMERICMESH_SYSLOG_TCP_PORT": str(PORTS.syslog_tcp),
            "CHIMERICMESH_IRC_PORT": str(PORTS.irc), "CHIMERICMESH_TELNET_PORT": str(PORTS.telnet)}
CHILD_ARGS = ["--http-port", str(PORTS.http), "--return-url=http://127.0.0.1:8000/#/home", "--watch-stdin"]
def test_the_child_starts_with_a_complete_demo_environment(tmp_path):
    env = good_env(tmp_path)
    seen = {}
    def serve(cfg, port, **kw):
        seen.update(cfg=cfg, port=port, **kw)
        return 0
    assert hub_mod.run_child(CHILD_ARGS, env, serve=serve) == 0
    assert seen["port"] == PORTS.http and seen["watch_stdin"] is True
    assert seen["cfg"].ports == PORTS and seen["cfg"].return_url == "http://127.0.0.1:8000/#/home"
    assert seen["home"] == Path(env["CHIMERICMESH_HOME"])
@pytest.mark.parametrize("change,reason", [
    ({"CHIMERICMESH_DEMO": None}, "CHIMERICMESH_DEMO"),
    ({"CHIMERICMESH_DEMO": "0"}, "CHIMERICMESH_DEMO"),
    ({"CHIMERICMESH_DB": None}, ":memory:"),
    ({"CHIMERICMESH_DB": "C:/real/mesh.db"}, ":memory:"),
    ({"CHIMERICMESH_HOME": None}, "home"),
    ({"CHIMERICMESH_HTTP_PORT": "9999"}, "port"),
    ({"CHIMERICMESH_BIND": "0.0.0.0"}, "127.0.0.1"),
])
def test_the_child_refuses_to_start_on_an_unsafe_environment(tmp_path, capsys, change, reason):
    env = good_env(tmp_path)
    for name, value in change.items():
        if value is None:
            env.pop(name)
        else:
            env[name] = value
    def serve(*a, **kw):
        raise AssertionError("must not serve")
    assert hub_mod.run_child(CHILD_ARGS, env, serve=serve) == 2
    assert reason in capsys.readouterr().err
def test_the_child_refuses_a_home_without_the_marker(tmp_path, capsys):
    env = good_env(tmp_path)
    (Path(env["CHIMERICMESH_HOME"]) / DEMO_MARKER).unlink()
    assert hub_mod.run_child(CHILD_ARGS, env, serve=lambda *a, **k: 0) == 2
    assert "marker" in capsys.readouterr().err
def test_the_child_refuses_unknown_arguments(tmp_path):
    env = good_env(tmp_path)
    assert hub_mod.run_child(["--http-port", "1", "--evil"], env, serve=lambda *a, **k: 0) == 2
# ---- stdin watch --------------------------------------------------------------------------------------
def test_watch_stdin_calls_back_at_end_of_file_of_a_pipe():
    read_fd, write_fd = os.pipe()
    stream = os.fdopen(read_fd, "rb")
    done = threading.Event()
    thread = watch_stdin(done.set, stream)
    os.write(write_fd, b"ignored bytes")
    time.sleep(0.1)
    assert not done.is_set(), "data on the pipe is not an end"
    os.close(write_fd)
    assert done.wait(3), "end-of-file ends the watch"
    thread.join(2)
    stream.close()
def test_watch_stdin_without_a_stream_counts_as_an_end(monkeypatch):
    monkeypatch.setattr("sys.stdin", None)
    done = threading.Event()
    watch_stdin(done.set)
    assert done.wait(3)
def test_watch_stdin_treats_a_broken_stream_as_an_end():
    class Broken(io.RawIOBase):
        def read(self, n=-1):
            raise OSError("closed")
    done = threading.Event()
    watch_stdin(done.set, Broken())
    assert done.wait(3)
# ---- foreground command (task 14.4) -------------------------------------------------------------------
def test_foreground_uses_a_fresh_temp_home_a_scrubbed_environment_and_no_stdin_watch(tmp_path):
    root = tmp_path / "tmp"
    root.mkdir()
    environ = {"PATH": "p", "CHIMERICMESH_WEBHOOK_URL": "http://127.0.0.1:9/x", "CHIMERICMESH_DB": "C:/real/db",
               "CHIMERICMESH_TOKEN_FILE": "C:/real/token", "CHIMERICMESH_HOME": "C:/real/home", "SECRET": "s"}
    seen = {}
    def serve(cfg, port, **kw):
        seen.update(cfg=cfg, port=port, env=dict(environ), exists=(Path(kw["home"]) / DEMO_MARKER).is_file(), **kw)
        return 0
    assert hub_mod.run_foreground(serve=serve, environ=environ, temp_root=root) == 0
    env = seen["env"]
    assert seen["watch_stdin"] is False and seen["exists"]
    assert env["CHIMERICMESH_DB"] == ":memory:" and env["CHIMERICMESH_DEMO"] == "1"
    assert "CHIMERICMESH_WEBHOOK_URL" not in env and "CHIMERICMESH_TOKEN_FILE" not in env and "SECRET" not in env
    assert env["CHIMERICMESH_HOME"] == str(seen["home"]) and Path(seen["home"]).parent == root
    assert Path(seen["home"]).name.startswith("chimericmesh-demo-")
    assert str(seen["port"]) == env["CHIMERICMESH_HTTP_PORT"] and seen["port"] not in (8000, 5514, 6667, 2323)
    assert list(root.iterdir()) == [], "the home is removed when the demo ends"
def test_foreground_ctrl_c_ends_quietly_and_removes_the_home(tmp_path, capsys):
    root = tmp_path / "tmp"
    root.mkdir()
    def serve(cfg, port, **kw):
        raise KeyboardInterrupt
    assert hub_mod.run_foreground(serve=serve, environ={}, temp_root=root) == 0
    assert list(root.iterdir()) == []
def test_foreground_removes_the_home_when_serving_fails(tmp_path):
    root = tmp_path / "tmp"
    root.mkdir()
    def serve(cfg, port, **kw):
        raise OSError("port in use")
    assert hub_mod.run_foreground(serve=serve, environ={}, temp_root=root) == 1
    assert list(root.iterdir()) == []