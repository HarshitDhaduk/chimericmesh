"""The mute gate in ``Hub.ingest`` and the stats skip (demo-mode task 8.3, R3.1, R3.2, R3.3, R3.5)."""
from __future__ import annotations

import asyncio
import logging
import socket

import httpx
import pytest

from chimericmesh.hub import Hub
from chimericmesh.mute.mutelist import UNASSIGNED
from mute_helpers import add_service, event, make_app


def _ingest(app, ev):
    return asyncio.run(app.state.hub.ingest(ev))


def _mute(app, key):
    asyncio.run(app.state.mutes.mute(key, "t"))


def _unmute(app, key):
    asyncio.run(app.state.mutes.unmute(key, "t"))


def _status(app, key):
    return app.state.services.status_of(key).to_dict()


@pytest.fixture
def app():
    app, store = make_app()
    add_service(app)
    yield app
    store.close()


def test_a_muted_event_leaves_no_trace(app, monkeypatch):
    hub = app.state.hub
    puts, said = [], []
    monkeypatch.setattr(hub.store.events, "put", lambda ev: puts.append(ev))

    async def say(channel, text):
        said.append(text)
    monkeypatch.setattr(hub, "say", say)
    _mute(app, "pg")
    before = (hub.total_events, dict(hub.total_by_source), len(hub.events), hub._event_seq)
    for n in range(10):
        out = _ingest(app, event(n=n))
        assert out.id == 0
    assert (hub.total_events, dict(hub.total_by_source), len(hub.events), hub._event_seq) == before
    assert puts == [] and said == []
    assert hub.incidents() == []
    st = _status(app, "pg")
    assert st["events_total"] == 0 and st["last_seen"] is None and st["error_rate"] == 0.0
    assert st["muted"] is True and st["events_dropped"] == 10
    assert hub.stats()["total_events"] == 0 and hub.rate() == 0.0


def test_unmuting_counts_again_and_keeps_the_dropped_counter(app):
    _mute(app, "pg")
    _ingest(app, event(n=1))
    _unmute(app, "pg")
    out = _ingest(app, event(n=2))
    assert out.id > 0
    st = _status(app, "pg")
    assert st["events_total"] == 1 and st["muted"] is False and st["events_dropped"] == 1
    _mute(app, "pg")
    _ingest(app, event(n=3))
    assert _status(app, "pg")["events_dropped"] == 2


def test_other_services_and_unassigned_are_unaffected(app):
    _mute(app, "pg")
    out = _ingest(app, event(app="stranger", n=1))          # matches no service
    assert out.id > 0
    assert _status(app, UNASSIGNED)["events_total"] == 1 and _status(app, UNASSIGNED)["muted"] is False


def test_unassigned_can_be_muted(app):
    _mute(app, UNASSIGNED)
    assert _ingest(app, event(app="stranger")).id == 0
    assert _ingest(app, event(app="pg")).id > 0
    st = _status(app, UNASSIGNED)
    assert st["muted"] is True and st["events_dropped"] == 1 and st["events_total"] == 0


def test_an_open_incident_of_a_muted_service_stays_as_it_was(app):
    hub = app.state.hub
    for n in range(3):
        _ingest(app, event(n=0))                           # same message: one cluster, FATAL opens it
    [inc] = hub.incidents(status="open")
    count, last_seen = inc.count, inc.last_seen
    _mute(app, "pg")
    for _ in range(5):
        _ingest(app, event(n=0))
    [after] = hub.incidents(status="open")
    assert after.id == inc.id and after.count == count and after.last_seen == last_seen
    assert not after.resolved


def test_a_raising_gate_ingests_the_event_and_logs_once(app, caplog):
    hub = app.state.hub

    def bad(ev):
        raise RuntimeError("gate bug")
    hub.gate = bad
    with caplog.at_level(logging.ERROR):
        assert _ingest(app, event(n=1)).id > 0
        assert _ingest(app, event(n=2)).id > 0
    assert len([r for r in caplog.records if "gate failed" in r.getMessage()]) == 1


def test_a_bare_hub_has_no_gate():
    hub = Hub()
    assert hub.gate is None
    assert asyncio.run(hub.ingest(event())).id == 1


def test_the_stats_skip_reads_the_same_list(app):
    reg = app.state.services
    _mute(app, "pg")
    reg.tag(event(n=1))
    assert _status(app, "pg")["events_total"] == 0
    _unmute(app, "pg")
    reg.tag(event(n=1))
    assert _status(app, "pg")["events_total"] == 1


def test_the_gate_costs_one_dict_lookup(app):
    """Perf sanity: with a muted key present, the gate on an unmuted event stays far below a microsecond
    budget that would show up next to the rest of ``ingest`` (a loose bound, so a busy machine passes)."""
    import time
    _mute(app, "pg")
    gate = app.state.hub.gate
    ev = event(app="stranger")
    n = 100_000
    start = time.perf_counter()
    for _ in range(n):
        gate(ev)
    per_call = (time.perf_counter() - start) / n
    assert per_call < 5e-6, per_call


def test_a_mute_check_that_raises_does_not_lose_the_event(app):
    def bad(key):
        raise RuntimeError("x")
    app.state.services.set_mute_check(bad)
    assert _ingest(app, event(n=1)).id > 0


# ---- file source: offsets advance while muted (R3.3) ------------------------------------------------

def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


NCSA = '{ip} - - [18/Nov/2026:10:00:01 +0000] "GET /orders/42 HTTP/1.1" 500 123 "-" "curl/8"\n'


def test_a_muted_file_source_keeps_reading_so_unmute_does_not_replay(tmp_path, monkeypatch):
    monkeypatch.setenv("CHIMERICMESH_DB", str(tmp_path / "db" / "m.db"))
    monkeypatch.setenv("CHIMERICMESH_BIND", "127.0.0.1")
    for name in ("SYSLOG", "IRC", "TELNET"):
        monkeypatch.setenv(f"CHIMERICMESH_{name}_PORT", "0")
    monkeypatch.setenv("CHIMERICMESH_SYSLOG_TCP_PORT", str(_free_port()))
    from chimericmesh.api import create_app
    app = create_app(start_listeners=True, enforce_access=False)
    hub = app.state.hub
    log = tmp_path / "access.log"
    log.write_text("")

    def file_events():
        return [e for e in hub.recent(500) if e.source == "file"]

    async def until(pred, timeout=8.0):
        end = asyncio.get_running_loop().time() + timeout
        while not pred():
            assert asyncio.get_running_loop().time() < end, "condition not reached"
            await asyncio.sleep(0.02)

    async def scenario(c):
        r = await c.post("/api/services", json={"id": "web", "name": "web"})
        assert r.status_code == 201
        r = await c.post("/api/services/web/log-sources", json={"path": str(log), "format": "ncsa"})
        assert r.status_code in (200, 201), r.text
        await asyncio.sleep(0.8)
        await app.state.mutes.mute("web", "t")
        with open(log, "a") as f:
            for _ in range(3):
                f.write(NCSA.format(ip="203.0.113.7"))
        await until(lambda: app.state.mutes.mutes.dropped["web"] >= 3)
        assert file_events() == []
        await app.state.mutes.unmute("web", "t")
        with open(log, "a") as f:
            f.write(NCSA.format(ip="203.0.113.8"))
        await until(lambda: len(file_events()) >= 1)
        await asyncio.sleep(0.3)
        assert len(file_events()) == 1                  # only the line written after the unmute
        assert app.state.mutes.mutes.dropped["web"] == 3

    async def main():
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as c:
                await scenario(c)
    asyncio.run(main())
