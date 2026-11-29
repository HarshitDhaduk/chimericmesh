"""Demo routes on both hubs (demo-mode task 14.2; R4.6, R4.7, R4.10)."""
from __future__ import annotations
import asyncio
import httpx
import pytest
from demo_helpers import FakeSpawner, make_home
from chimericmesh.api import build_registry, create_app
from chimericmesh.demo.config import DemoConfig
from chimericmesh.demo.ports import DemoPorts, NoFreePorts
from chimericmesh.demo.supervisor import DemoFailed, DemoStatus, TooSoon
from chimericmesh.store import Store
INTENT = {"X-Chimericmesh-Intent": "demo"}
RUNNING = DemoStatus("running", 41001, "http://127.0.0.1:41001/", 4321, None)
OFF = DemoStatus("off")
class FakeSupervisor:
    def __init__(self, start=RUNNING, raises=None):
        self.calls: list[tuple] = []
        self.start_result, self.raises, self.current = start, raises, OFF
    def status(self):
        return self.current
    async def start(self, return_url="/"):
        self.calls.append(("start", return_url))
        if self.raises is not None:
            raise self.raises
        self.current = self.start_result
        return self.current
    async def stop(self):
        self.calls.append(("stop",))
        self.current = OFF
        return self.current
    async def aclose(self):
        self.calls.append(("aclose",))
def call(app, method, url, *, headers=None, client=("127.0.0.1", 5000), host="127.0.0.1"):
    async def run():
        transport = httpx.ASGITransport(app=app, client=client)
        async with httpx.AsyncClient(transport=transport, base_url=f"http://{host}") as c:
            return await c.request(method, url, headers=headers or {})
    return asyncio.run(run())
@pytest.fixture
def real():
    store = Store.open(":memory:", registry=build_registry())
    app = create_app(store=store, start_listeners=False)
    fake = FakeSupervisor()
    app.state.demo_supervisor = fake
    yield app, fake
    store.close()
@pytest.fixture
def demo(tmp_path):
    exits = []
    home = make_home(tmp_path, "chimericmesh-demo-routes")
    cfg = DemoConfig(return_url="http://127.0.0.1:8000/#/home", home=str(home),
                     ports=DemoPorts(41001, 41002, 41003, 41004, 41005), spawner=FakeSpawner(),
                     exit_hook=lambda: exits.append(1))
    store = Store.open(":memory:", registry=build_registry())
    app = create_app(store=store, start_listeners=False, enforce_access=False, demo=cfg)
    yield app, exits
    store.close()
def test_start_without_the_intent_header_is_400_and_starts_nothing(real):
    app, fake = real
    for headers in (None, {"X-Chimericmesh-Intent": "other"}, {"X-Chimericmesh-Intent": ""}):
        r = call(app, "POST", "/api/demo/start", headers=headers)
        assert r.status_code == 400 and "X-Chimericmesh-Intent" in r.json()["detail"]
    assert fake.calls == []
def test_start_with_the_header_needs_no_token_and_returns_the_running_status(real, monkeypatch):
    monkeypatch.delenv("CHIMERICMESH_HTTP_PORT", raising=False)   # the default port, whatever the shell running pytest has set
    app, fake = real
    assert app.state.access.enforce is True
    r = call(app, "POST", "/api/demo/start", headers=INTENT)
    assert r.status_code == 200
    assert r.json() == {"state": "running", "http_port": 41001, "url": "http://127.0.0.1:41001/", "pid": 4321,
                        "error": None}
    assert fake.calls == [("start", "http://127.0.0.1:8000/#/home")]
def test_the_return_url_uses_the_configured_http_port(real, monkeypatch):
    monkeypatch.setenv("CHIMERICMESH_HTTP_PORT", "18741")
    app, fake = real
    assert call(app, "POST", "/api/demo/start", headers=INTENT).status_code == 200
    assert fake.calls == [("start", "http://127.0.0.1:18741/#/home")]
def test_the_return_url_comes_from_the_hubs_own_port_not_the_request(real, monkeypatch):
    app, fake = real
    call(app, "POST", "/api/demo/start", headers={**INTENT, "Referer": "http://evil/", "X-Forwarded-Host": "evil.example"},
         host="localhost")
    assert fake.calls[0][1].startswith("http://127.0.0.1:") and fake.calls[0][1].endswith("/#/home")
def test_start_from_a_non_loopback_client_is_refused(real):
    app, fake = real
    r = call(app, "POST", "/api/demo/start", headers=INTENT, client=("192.0.2.7", 1))
    assert r.status_code == 403 and fake.calls == []
    r = call(app, "POST", "/api/demo/stop", headers=INTENT, client=("192.0.2.7", 1))
    assert r.status_code == 403 and fake.calls == []
def test_a_foreign_host_header_is_refused_by_the_host_check(real):
    app, fake = real
    r = call(app, "POST", "/api/demo/start", headers=INTENT, host="evil.example")
    assert r.status_code in (400, 403, 421) and fake.calls == []
def test_a_cross_site_browser_request_is_blocked_by_the_origin_check(real):
    app, fake = real
    r = call(app, "POST", "/api/demo/start", headers={**INTENT, "Origin": "http://evil.example"})
    assert r.status_code == 403 and fake.calls == []
@pytest.mark.parametrize("error,status,body", [
    (TooSoon(1.5), 429, {"detail": "the demo was stopped a moment ago", "retry_after": 1.5}),
    (NoFreePorts("none"), 503, {"detail": "no free ports"}),
    (DemoFailed("the demo hub was not ready in time"), 503,
     {"detail": "the demo could not start", "reason": "the demo hub was not ready in time"}),
])
def test_start_errors(real, error, status, body):
    app, fake = real
    fake.raises = error
    r = call(app, "POST", "/api/demo/start", headers=INTENT)
    assert r.status_code == status and r.json() == body
    if status == 429:
        assert r.headers["retry-after"] == "2"
def test_status_is_open_and_reports_the_supervisor(real):
    app, fake = real
    assert call(app, "GET", "/api/demo/status").json() == {"state": "off", "http_port": None, "url": None,
                                                           "pid": None, "error": None}
    fake.current = RUNNING
    assert call(app, "GET", "/api/demo/status").json()["state"] == "running"
def test_stop_needs_the_header_and_stops(real):
    app, fake = real
    assert call(app, "POST", "/api/demo/stop").status_code == 400 and fake.calls == []
    fake.current = RUNNING
    r = call(app, "POST", "/api/demo/stop", headers=INTENT)
    assert r.status_code == 200 and r.json()["state"] == "off" and fake.calls == [("stop",)]
def test_no_response_carries_cors_headers(real):
    app, _ = real
    for method, url, headers in (("GET", "/api/demo/status", {"Origin": "http://evil.example"}),
                                 ("POST", "/api/demo/start", INTENT), ("POST", "/api/demo/start", None)):
        r = call(app, method, url, headers=headers)
        assert not any(name.lower().startswith("access-control-") for name in r.headers)
def test_the_real_hub_shutdown_stops_the_demo(real):
    from fastapi.testclient import TestClient
    app, fake = real
    with TestClient(app):
        pass
    assert ("aclose",) in fake.calls
# ---- the demo hub ---------------------------------------------------------------------------------------
def test_demo_hub_status_has_the_same_shape_and_is_running(demo):
    app, _ = demo
    body = call(app, "GET", "/api/demo/status").json()
    assert body["state"] == "running" and body["http_port"] == 41001 and body["url"] == "http://127.0.0.1:41001/"
    assert set(body) == {"state", "http_port", "url", "pid", "error"} and isinstance(body["pid"], int)
def test_demo_hub_has_no_start_or_stop(demo):
    app, _ = demo
    assert call(app, "POST", "/api/demo/start", headers=INTENT).status_code in (404, 405)
    assert call(app, "POST", "/api/demo/stop", headers=INTENT).status_code in (404, 405)
def test_exit_needs_the_header_and_loopback_then_asks_the_process_to_end(demo):
    app, exits = demo
    assert call(app, "POST", "/api/demo/exit").status_code == 400
    assert call(app, "POST", "/api/demo/exit", headers=INTENT, client=("192.0.2.7", 1)).status_code == 403
    assert exits == []
    r = call(app, "POST", "/api/demo/exit", headers=INTENT)
    assert r.status_code == 200 and r.json() == {"ok": True, "return_url": "http://127.0.0.1:8000/#/home"}
    assert exits == [1]
