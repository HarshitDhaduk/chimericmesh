"""The demo scan engine: same signature as ``run_scan_sync``, no OS tool, no file, no network (task 12.3, R5.5)."""
from __future__ import annotations

import asyncio
import builtins
import inspect
import subprocess
import threading
import time
from pathlib import Path

import pytest

from chimericmesh.demo.engine import make_demo_engine, run_demo_scan_sync
from chimericmesh.discovery.accept import AcceptBody, Acceptor, RegistrySink
from chimericmesh.discovery.catalog import load_catalog
from chimericmesh.discovery.engine import run_scan_sync
from chimericmesh.discovery.manager import ScanManager
from chimericmesh.discovery.models import ScanInputs
from chimericmesh.discovery.schema import discovery_registry
from chimericmesh.events import Event
from chimericmesh.hub import Hub
from chimericmesh.services.registry import ServiceRegistry
from chimericmesh.store import Store

FORMATS = frozenset({"syslog-text", "ncsa", "w3c", "xferlog", "plain"})
DEMO = load_catalog(FORMATS, resource="demo_apps.json")
SAMPLES = [(4101, "demo-orders-api"), (4102, "demo-spooler"), (4103, "demo-mail-bridge")]


class Boom:
    """Any use of the OS runner, process reader or file probe fails the test."""

    def __getattr__(self, name):
        raise AssertionError(f"the demo scan used the OS: {name}")


def inputs(os_name="linux", catalog=None):
    return ScanInputs(os_name=os_name, is_admin=False, own_pid=1, env={}, catalog=catalog or DEMO.catalog,
                      covered={}, dismissed=frozenset(), known_formats=FORMATS)


def scan(procs=SAMPLES, os_name="linux", **kw):
    return run_demo_scan_sync(inputs(os_name), Boom(), Boom(), Boom(), iter(f"sg{i}" for i in range(1, 99)).__next__,
                              threading.Event(), procs=procs, **kw)


def test_the_signature_starts_like_run_scan_sync_and_extras_are_keyword_only():
    mine = list(inspect.signature(run_demo_scan_sync).parameters.values())
    real = list(inspect.signature(run_scan_sync).parameters.values())
    assert [p.name for p in mine[:6]] == [p.name for p in real[:6]]
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in mine[6:])
    assert any(p.name == "clock" for p in mine)
    assert list(inspect.signature(make_demo_engine(lambda: ())).parameters) == [p.name for p in real[:6]]


@pytest.mark.parametrize("os_name", ["linux", "windows", "macos"])
def test_three_suggestions_from_the_sample_list_on_every_os(os_name):
    out = scan(os_name=os_name)
    assert out.state == "done" and out.demo is True and out.limited is False and out.reason == ""
    assert [s.app_id for s in out.suggestions] == ["demo-orders-api", "demo-spooler", "demo-mail-bridge"]
    assert [s.evidence.pid for s in out.suggestions] == [4101, 4102, 4103]
    assert all(s.network_only and s.candidates == () and s.confidence == "high" for s in out.suggestions)
    assert [s.protocols for s in out.suggestions] == [("syslog-udp",), ("telnet",), ("irc",)]
    assert (out.processes_seen, out.listeners_seen) == (3, 0)


def test_a_sample_that_exited_is_not_reported():
    out = scan(procs=SAMPLES[:2])
    assert [s.app_id for s in out.suggestions] == ["demo-orders-api", "demo-spooler"]
    assert scan(procs=[]).suggestions == ()


def test_the_real_machine_is_never_listed():
    out = scan(procs=SAMPLES + [(9, "nginx"), (10, "sshd")])
    assert [s.app_id for s in out.suggestions] == ["demo-orders-api", "demo-spooler", "demo-mail-bridge"]


def test_no_os_tool_file_or_network_call(monkeypatch):
    import socket

    seen: list[str] = []

    def recorder(name, original):
        def wrapper(*a, **k):
            seen.append(name)
            return original(*a, **k)
        return wrapper

    def fail(*a, **k):
        raise AssertionError("the demo scan reached the OS")

    monkeypatch.setattr(subprocess, "Popen", fail)
    monkeypatch.setattr(subprocess, "run", fail)
    monkeypatch.setattr(socket.socket, "connect", fail)
    monkeypatch.setattr(builtins, "open", recorder("open", builtins.open))
    monkeypatch.setattr(Path, "read_text", recorder("read_text", Path.read_text))
    monkeypatch.setattr(Path, "stat", recorder("stat", Path.stat))
    assert len(scan().suggestions) == 3
    assert seen == []

def test_the_engine_source_has_no_process_file_or_network_api():
    import chimericmesh.demo.engine as mod
    text = Path(mod.__file__).read_text(encoding="utf-8")
    for needle in ("subprocess", "open(", "socket", "os.system", "urllib", "httpx", "tasklist", "Path("):
        assert needle not in text


def test_the_engine_survives_a_cancelled_scan():
    cancel = threading.Event()
    cancel.set()
    out = run_demo_scan_sync(inputs(), Boom(), Boom(), Boom(), lambda: "sg1", cancel, procs=SAMPLES)
    assert out.state == "done" and out.demo is True and out.limited is True


def test_the_factory_reads_the_sample_list_at_scan_time():
    current: list[tuple[int, str]] = []
    engine = make_demo_engine(lambda: tuple(current))
    args = (inputs(), Boom(), Boom(), Boom(), lambda: "sg1", threading.Event())
    assert engine(*args).suggestions == ()
    current.append(SAMPLES[0])
    assert [s.app_id for s in engine(*args).suggestions] == ["demo-orders-api"]


def test_a_failing_sample_list_gives_a_failed_scan_not_an_exception():
    def broken():
        raise RuntimeError("supervisor is gone")
    out = make_demo_engine(broken)(inputs(), Boom(), Boom(), Boom(), lambda: "sg1", threading.Event())
    assert out.state == "failed" and out.demo is True and out.suggestions == ()


def test_manager_runs_the_demo_engine_and_accept_creates_three_services(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    store = Store.open(":memory:", registry=discovery_registry())
    registry = ServiceRegistry.load(store, state=Hub(store=store), protected=[str(home / ".c")], home=str(home))
    registry.set_known_formats(FORMATS)
    manager = ScanManager(load=DEMO, engine=make_demo_engine(lambda: SAMPLES), runner=Boom(), procfs=Boom(), fs=Boom(),
                          store=store, registry=registry, known_formats=FORMATS, now=time.time, os_name="linux",
                          is_admin=False, own_pid=1, env={})
    acceptor = Acceptor(manager, RegistrySink(registry), registry, store, FORMATS)

    async def go():
        started = await manager.start(actor="rest:test")
        for _ in range(500):
            if started.state != "running":
                break
            await asyncio.sleep(0.01)
        body = started.to_dict()
        for sug in started.suggestions:
            await acceptor.accept(sug.suggestion_id, AcceptBody(id=sug.app_id.removeprefix("demo-"),
                                                                name=sug.name, log_paths=()), actor="rest:test")
        await manager.aclose()
        return body

    try:
        body = asyncio.run(go())
        assert body["state"] == "done" and body["demo"] is True and body["processes_seen"] == 3
        assert [s["network_only"] for s in body["suggestions"]] == [True, True, True]
        services = {s.id: s for s in registry.list()}
        assert set(services) == {"orders-api", "spooler", "mail-bridge"}
        assert registry.log_sources() == []
        for app, sid in (("orders-api", "orders-api"), ("telnet", "spooler"), ("#ops", "mail-bridge")):
            assert registry.tag(Event(source="x", host="h", app=app, severity=3, message="m")).service_id == sid
    finally:
        store.close()


def test_rescan_after_accepting_the_samples_offers_none_of_them_again(tmp_path):
    """ui-polish bug 3: scan, accept all with the proposed id, rescan. The second scan must not offer the
    same apps again (Accept then failed with "service 'demo-orders-api' already exists")."""
    home = tmp_path / "home"
    home.mkdir()
    store = Store.open(":memory:", registry=discovery_registry())
    registry = ServiceRegistry.load(store, state=Hub(store=store), protected=[str(home / ".c")], home=str(home))
    registry.set_known_formats(FORMATS)
    manager = ScanManager(load=DEMO, engine=make_demo_engine(lambda: SAMPLES), runner=Boom(), procfs=Boom(), fs=Boom(),
                          store=store, registry=registry, known_formats=FORMATS, now=time.time, os_name="linux",
                          is_admin=False, own_pid=1, env={})
    acceptor = Acceptor(manager, RegistrySink(registry), registry, store, FORMATS)
    async def scan_once():
        started = await manager.start(actor="rest:test")
        for _ in range(500):
            if started.state != "running":
                break
            await asyncio.sleep(0.01)
        return started
    async def go():
        first = await scan_once()
        for sug in first.suggestions:
            await acceptor.accept(sug.suggestion_id, AcceptBody(id=sug.app_id, name=sug.name, log_paths=()),
                                  actor="rest:test")
        second = await scan_once()
        await manager.aclose()
        return first, second
    try:
        first, second = asyncio.run(go())
        assert len(first.suggestions) == 3
        assert {s.id for s in registry.list()} == {"demo-orders-api", "demo-spooler", "demo-mail-bridge"}
        assert second.state == "done" and second.suggestions == ()
    finally:
        store.close()