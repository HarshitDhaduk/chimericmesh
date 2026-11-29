"""F3 (demo-mode R1.3, R1.4): events reach the service page over the real UDP listener, and the page says why not.

Live finding (see .agents/tasks/demo-mode-impl/f3-report.md): the `proxy` service on the user's hub had empty
`hosts`, `app_names` and `log_sources`, so no event could match it. The rules below are the spec's; the visible
signals (hub version, a plain hint on a service that never matched) are what was missing.
"""
from __future__ import annotations
import asyncio
import socket
import httpx
from approvals_helpers import collect_garbage  # noqa: F401  (autouse: frees apps and their stores)
from chimericmesh import __version__
from chimericmesh.api import create_app
from chimericmesh.hub import Hub
from chimericmesh.listeners import start_syslog
BASE = "http://127.0.0.1:8000"
def free_udp_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port
def datagram(app: str, host: str = "web01", n: int = 0) -> bytes:
    return f"<131>Nov 28 18:18:22 {host} {app}[21556]: upstream timed out connecting to 127.0.0.1:19099 #{n}".encode()
async def until(pred, timeout: float = 5.0):
    end = asyncio.get_running_loop().time() + timeout
    while True:
        got = await pred()
        if got:
            return got
        if asyncio.get_running_loop().time() > end:
            raise AssertionError("condition not reached")
        await asyncio.sleep(0.02)
def send(port: int, payloads: list[bytes]) -> None:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    for p in payloads:
        s.sendto(p, ("127.0.0.1", port))
    s.close()
async def run_case(body):
    hub = Hub()
    app = create_app(hub, start_listeners=False)
    port = free_udp_port()
    transport = await start_syslog(hub, "127.0.0.1", port)
    try:
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 4000)), base_url=BASE)
        async with client as c:
            return await body(c, port)
    finally:
        transport.close()
        app.state.store.close()
async def create(c, sid, **fields):
    r = await c.post("/api/services", json={"id": sid, "name": sid, **fields})
    assert r.status_code in (200, 201), r.text
async def status(c, sid):
    return (await c.get(f"/api/services/{sid}")).json()
def test_r1_3_service_created_before_the_first_events_gets_them():
    async def body(c, port):
        await create(c, "proxy", app_names=["Proxy-Worker"])
        send(port, [datagram("proxy-worker", n=i) for i in range(5)])
        async def seen():
            s = await status(c, "proxy")
            return s if s["events_total"] >= 5 else None
        s = await until(seen)
        assert s["state"] != "never_seen" and s["last_seen"] is not None          # a
        live = (await c.get("/api/events", params={"service_id": "proxy", "limit": 50})).json()
        assert len(live) == 5 and {e["service_id"] for e in live} == {"proxy"}    # b
        assert s["error_rate"] > 0                                                # c (severity 3)
        inc = [i for i in (await c.get("/api/incidents", params={"service_id": "proxy"})).json()]
        assert inc and all(i["service_id"] == "proxy" for i in inc)               # d
    asyncio.run(run_case(body))
def test_r1_3_service_created_after_the_first_events_gets_the_later_ones_only():
    async def body(c, port):
        send(port, [datagram("proxy-worker", n=i) for i in range(3)])
        async def arrived():
            return (await c.get("/api/stats")).json()["total_events"] >= 3
        await until(arrived)
        await create(c, "proxy", app_names=["proxy-worker"])
        assert (await status(c, "proxy"))["state"] == "never_seen"   # D13: no retroactive tagging
        send(port, [datagram("proxy-worker", n=10 + i) for i in range(4)])
        async def seen():
            s = await status(c, "proxy")
            return s if s["events_total"] >= 4 else None
        s = await until(seen)
        assert s["events_total"] == 4
        incs = (await c.get("/api/incidents", params={"service_id": "proxy"})).json()
        assert incs and all(i["service_id"] == "proxy" for i in incs)
    asyncio.run(run_case(body))
def test_a_service_with_no_host_app_name_or_log_source_never_matches_even_if_its_name_equals_the_app():
    """The live finding: name `proxy-worker` is only a label; matching uses hosts, app_names and log sources."""
    async def body(c, port):
        await create(c, "proxy", name="proxy-worker")
        send(port, [datagram("proxy-worker", n=i) for i in range(3)])
        async def arrived():
            return (await c.get("/api/stats")).json()["total_events"] >= 3
        await until(arrived)
        s = await status(c, "proxy")
        assert s["state"] == "never_seen" and s["events_total"] == 0
        assert (await c.get("/api/events", params={"service_id": "proxy"})).json() == []
        un = await status(c, "unassigned")
        assert un["events_total"] >= 3
    asyncio.run(run_case(body))
def test_ui_config_carries_the_hub_version():
    async def body(c, port):
        cfg = (await c.get("/api/ui-config")).json()
        assert cfg["version"] == __version__ and isinstance(cfg["version"], str) and cfg["version"]
    asyncio.run(run_case(body))
