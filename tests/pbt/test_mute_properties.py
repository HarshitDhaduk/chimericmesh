"""Properties 1 and 2 of demo-mode: mute accounting and no trace (task 8.3, R3.1, R3.2)."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "unit"))
from mute_helpers import add_service, event, make_app  # noqa: E402

KEYS = ("pg", "unassigned")
OPS = st.lists(
    st.tuples(st.sampled_from(("mute", "unmute", "ingest")), st.sampled_from(KEYS)), max_size=30)


def _event_for(key: str, n: int):
    return event(app="pg" if key == "pg" else "stranger", n=n)


@settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(OPS)
def test_property_1_mute_accounting(ops):
    app, store = make_app()
    try:
        add_service(app)
        hub, mutes, registry = app.state.hub, app.state.mutes, app.state.services

        async def drive():
            kept = {k: 0 for k in KEYS}
            dropped = {k: 0 for k in KEYS}
            muted = {k: False for k in KEYS}
            for i, (op, key) in enumerate(ops):
                if op == "mute":
                    await mutes.mute(key, "t")
                    muted[key] = True
                elif op == "unmute":
                    await mutes.unmute(key, "t")
                    muted[key] = False
                else:
                    out = await hub.ingest(_event_for(key, i))
                    if muted[key]:
                        dropped[key] += 1
                        assert out.id == 0
                    else:
                        kept[key] += 1
                        assert out.id > 0
            return kept, dropped
        kept, dropped = asyncio.run(drive())
        for key in KEYS:
            status = registry.status_of(key)
            assert status.events_total == kept[key]
            assert status.events_dropped == dropped[key]
        assert hub.total_events == sum(kept.values())
    finally:
        store.close()


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.integers(min_value=1, max_value=12))
def test_property_2_a_dropped_event_leaves_no_trace(n):
    app, store = make_app()
    try:
        add_service(app)
        hub = app.state.hub
        puts = []
        original = hub.store.events.put
        hub.store.events.put = lambda ev: puts.append(ev) or original(ev)
        asyncio.run(app.state.mutes.mute("pg", "t"))
        for i in range(n):
            asyncio.run(hub.ingest(event(n=i)))
        assert puts == [] and list(hub.events) == [] and hub.total_events == 0
        assert hub.incidents() == [] and hub.list_proposals() == []
        assert hub._event_seq == 0
        rows = store.read_sync(lambda tx: (
            tx.one("SELECT COUNT(*) FROM incidents")[0], tx.one("SELECT COUNT(*) FROM proposals")[0]),
            allow_blocking=True)
        assert rows == (0, 0)
    finally:
        store.close()
