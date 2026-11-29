"""The demo agent and the sample supervisor in the demo hub's lifespan (demo-mode task 14.3; R5.4, R5.7, R7.3)."""
from __future__ import annotations
import asyncio
import sys
import time
import pytest
from fastapi.testclient import TestClient
from demo_helpers import FakeSpawner, make_home
from chimericmesh.api import build_registry, create_app
from chimericmesh.demo.agent import ACTION, DETAILS, run_demo_agent
from chimericmesh.demo.config import DemoConfig
from chimericmesh.demo.launcher import APPS_MODULE
from chimericmesh.demo.ports import DemoPorts
from chimericmesh.demo.samples import SampleSupervisor
from chimericmesh.demo.scenario import SAMPLE_APP_IDS
from chimericmesh.store import Store
PORTS = DemoPorts(41001, 41002, 41003, 41004, 41005)
class FakeHub:
    def __init__(self, after: int = 0):
        self.polls = 0
        self.after = after
        self.proposals: list[tuple] = []
        self.completed: list[str] = []
    def incidents(self, *, status=None, service_id=None, limit=None):
        self.polls += 1
        assert status == "open"
        if self.polls <= self.after:
            return []
        return [type("Inc", (), {"id": "inc-7"})(), type("Inc", (), {"id": "inc-8"})()]
    async def create_proposal(self, incident_id, action, details="", *, extra=None):
        self.proposals.append((incident_id, action, details))
        return object()
    async def complete(self, *a, **k):
        self.completed.append("x")
class Ticker:
    def __init__(self):
        self.t = 0.0
        self.slept: list[float] = []
    def clock(self):
        return self.t
    async def sleep(self, seconds):
        self.slept.append(seconds)
        self.t += seconds
        await asyncio.sleep(0)
def test_the_agent_makes_one_proposal_for_the_first_open_incident_and_never_completes_it():
    hub, tick = FakeHub(after=3), Ticker()
    asyncio.run(run_demo_agent(hub, poll=1.0, max_wait=120.0, sleep=tick.sleep, clock=tick.clock))
    assert hub.proposals == [("inc-7", ACTION, DETAILS)]
    assert hub.completed == [] and hub.polls == 4 and tick.slept == [1.0, 1.0, 1.0]
    assert "Approve or deny" in DETAILS and len(ACTION) <= 200 and len(DETAILS) <= 500
def test_the_agent_gives_up_after_the_wait_and_proposes_nothing():
    hub, tick = FakeHub(after=10**9), Ticker()
    asyncio.run(run_demo_agent(hub, poll=1.0, max_wait=5.0, sleep=tick.sleep, clock=tick.clock))
    assert hub.proposals == [] and 5 <= hub.polls <= 7
def test_the_agent_survives_a_failing_poll_and_a_failing_proposal():
    class Flaky(FakeHub):
        def incidents(self, **kw):
            self.polls += 1
            if self.polls == 1:
                raise RuntimeError("store busy")
            return super().incidents(**kw)
        async def create_proposal(self, *a, **k):
            raise RuntimeError("boom")
    hub, tick = Flaky(), Ticker()
    asyncio.run(run_demo_agent(hub, poll=1.0, max_wait=30.0, sleep=tick.sleep, clock=tick.clock))
    assert hub.polls >= 2
def test_the_agent_stops_when_cancelled():
    async def go():
        task = asyncio.ensure_future(run_demo_agent(FakeHub(after=10**9), poll=0.01, max_wait=1000.0))
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    asyncio.run(go())
# ---- the lifespan ---------------------------------------------------------------------------------------
def make(tmp_path, *, demo: bool = True, spawner=None, poll: float = 0.05):
    store = Store.open(":memory:", registry=build_registry())
    if not demo:
        return create_app(store=store, start_listeners=False, enforce_access=False), store, None
    home = make_home(tmp_path, "chimericmesh-demo-agent")
    cfg = DemoConfig(return_url="/", home=str(home), ports=PORTS, spawner=spawner or FakeSpawner(), agent_poll=poll)
    return create_app(store=store, start_listeners=False, enforce_access=False, demo=cfg), store, cfg
def test_the_demo_lifespan_starts_all_samples_and_stops_them_at_shutdown(tmp_path):
    spawner = FakeSpawner()
    app, store, cfg = make(tmp_path, spawner=spawner)
    try:
        with TestClient(app):
            assert [h.argv[3] for h in spawner.started] == list(SAMPLE_APP_IDS)
            assert all(h.argv[:3] == [sys.executable, "-m", APPS_MODULE] for h in spawner.started)
            assert all(h.cwd == cfg.home for h in spawner.started)
            assert all(h.poll() is None for h in spawner.started)
            assert app.state.samples.procs() == [(h.pid, f"demo-{a}") for h, a in zip(spawner.started, SAMPLE_APP_IDS)]
        assert all(h.poll() is not None and "close_stdin" in h.calls for h in spawner.started)
    finally:
        store.close()
def test_a_sample_that_exits_is_no_longer_reported(tmp_path):
    spawner = FakeSpawner()
    app, store, _ = make(tmp_path, spawner=spawner)
    try:
        with TestClient(app):
            spawner.started[1].die()
            assert [name for _, name in app.state.samples.procs()] == ["demo-orders-api", "demo-mail-bridge"]
    finally:
        store.close()
def test_the_sample_environment_has_no_real_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("CHIMERICMESH_WEBHOOK_URL", "http://127.0.0.1:9/x")
    monkeypatch.setenv("CHIMERICMESH_TOKEN_FILE", "C:/real/admin.token")
    spawner = FakeSpawner()
    app, store, _ = make(tmp_path, spawner=spawner)
    try:
        with TestClient(app):
            for handle in spawner.started:
                assert "CHIMERICMESH_WEBHOOK_URL" not in handle.env and "CHIMERICMESH_TOKEN_FILE" not in handle.env
    finally:
        store.close()
def test_the_demo_agent_creates_one_pending_proposal_once_an_incident_is_open(tmp_path):
    app, store, _ = make(tmp_path)
    try:
        with TestClient(app) as client:
            assert client.get("/api/proposals").json() == []
            assert client.post("/api/demo/storm").status_code == 202
            deadline = time.time() + 10
            found: list[dict] = []
            while time.time() < deadline and not found:
                time.sleep(0.05)
                found = client.get("/api/proposals").json()
            assert len(found) == 1
            prop = found[0]
            assert prop["status"] == "pending" and prop["action"] == ACTION
            time.sleep(0.3)
            assert len(client.get("/api/proposals").json()) == 1, "one proposal only"
            assert client.get("/api/proposals/" + prop["id"]).json()["status"] == "pending", "never completed"
    finally:
        store.close()
def test_the_demo_proposal_can_be_approved_or_denied_without_a_token(tmp_path):
    app, store, _ = make(tmp_path)
    try:
        with TestClient(app) as client:
            client.post("/api/demo/storm")
            deadline = time.time() + 10
            found: list[dict] = []
            while time.time() < deadline and not found:
                time.sleep(0.05)
                found = client.get("/api/proposals").json()
            r = client.post(f"/api/proposals/{found[0]['id']}/decide", json={"approve": False, "by": "visitor"})
            assert r.status_code == 200 and r.json()["status"] == "denied"
    finally:
        store.close()
def test_a_normal_hub_has_no_agent_and_no_samples(tmp_path):
    app, store, _ = make(tmp_path, demo=False)
    try:
        assert app.state.samples is None and app.state.demo_agent is None
        with TestClient(app) as client:
            client.post("/api/demo/storm")
            time.sleep(0.3)
            assert client.get("/api/proposals").json() == []
    finally:
        store.close()
def test_sample_supervisor_starts_none_when_one_fails_to_start(tmp_path):
    spawner = FakeSpawner(fail_on_call=2)
    home = make_home(tmp_path, "chimericmesh-demo-samples")
    sup = SampleSupervisor(spawner, PORTS, {}, str(home))
    with pytest.raises(OSError):
        sup.start()
    assert sup.procs() == []
    assert all(h.poll() is not None for h in spawner.started)
def test_sample_supervisor_stop_is_repeatable(tmp_path):
    spawner = FakeSpawner()
    home = make_home(tmp_path, "chimericmesh-demo-samples2")
    sup = SampleSupervisor(spawner, PORTS, {}, str(home))
    sup.stop()
    sup.start()
    assert len(sup.procs()) == 3
    sup.stop()
    sup.stop()
    assert sup.procs() == []
