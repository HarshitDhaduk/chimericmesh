"""Mute REST routes, status fields, ingest answer and audit (demo-mode task 9, R3.6, R3.7, R3.10)."""
from __future__ import annotations

import pytest

from chimericmesh.parsers import parse_syslog
from chimericmesh.store import StoreError
from mute_helpers import LINE, add_service, call, make_app


@pytest.fixture
def env():
    app, store = make_app(enforce=True)
    add_service(app)
    token = app.state.access.tokens.current()
    yield app, store, token
    store.close()


def _ingest(app, text=None, **kw):
    return call(app, "POST", "/api/ingest", json={"source": "syslog", "line": text or LINE.format(app="pg", n=1)}, **kw)


def test_mute_needs_the_token_and_unmute_does_not(env):
    app, _, token = env
    assert call(app, "PUT", "/api/services/pg/mute").status_code == 401
    assert call(app, "PUT", "/api/services/pg/mute", token="wrong").status_code == 401
    r = call(app, "PUT", "/api/services/pg/mute", token=token)
    assert r.status_code == 200 and r.json() == {"service_id": "pg", "muted": True, "events_dropped": 0}
    r = call(app, "DELETE", "/api/services/pg/mute")             # no token
    assert r.status_code == 200 and r.json() == {"service_id": "pg", "muted": False, "events_dropped": 0}


def test_an_unauthorised_mute_does_not_mute(env):
    app, _, _ = env
    call(app, "PUT", "/api/services/pg/mute")
    assert app.state.mutes.mutes.is_muted("pg") is False


def test_wrong_tokens_hit_the_usual_limiter(env):
    app, _, token = env
    codes = [call(app, "PUT", "/api/services/pg/mute", token="nope").status_code for _ in range(12)]
    assert codes[0] == 401 and codes[-1] == 429
    assert app.state.mutes.mutes.is_muted("pg") is False


def test_both_are_idempotent(env):
    app, _, token = env
    for _ in range(2):
        r = call(app, "PUT", "/api/services/pg/mute", token=token)
        assert r.status_code == 200 and r.json()["muted"] is True
    for _ in range(2):
        r = call(app, "DELETE", "/api/services/pg/mute")
        assert r.status_code == 200 and r.json()["muted"] is False


def test_unknown_id_is_404_for_both(env):
    app, _, token = env
    assert call(app, "PUT", "/api/services/ghost/mute", token=token).status_code == 404
    assert call(app, "DELETE", "/api/services/ghost/mute").status_code == 404


def test_unassigned_is_accepted(env):
    app, _, token = env
    r = call(app, "PUT", "/api/services/unassigned/mute", token=token)
    assert r.status_code == 200 and r.json()["service_id"] == "unassigned" and r.json()["muted"] is True
    assert call(app, "DELETE", "/api/services/unassigned/mute").json()["muted"] is False


def test_the_services_routes_still_refuse_to_edit_unassigned(env):
    app, _, token = env
    assert call(app, "DELETE", "/api/services/unassigned", token=token).status_code == 403


def test_get_mutes_lists_keys_and_counters(env):
    app, _, token = env
    assert call(app, "GET", "/api/mutes").json() == {"muted": [], "dropped": {}}
    call(app, "PUT", "/api/services/pg/mute", token=token)
    _ingest(app)
    _ingest(app)
    body = call(app, "GET", "/api/mutes").json()
    assert [m["service_id"] for m in body["muted"]] == ["pg"] and body["muted"][0]["muted_at"] > 0
    assert body["dropped"] == {"pg": 2}


def test_status_fields_in_list_and_single(env):
    app, _, token = env
    rows = {s["id"]: s for s in call(app, "GET", "/api/services").json()}
    assert rows["pg"]["muted"] is False and rows["pg"]["events_dropped"] == 0
    assert rows["unassigned"]["muted"] is False
    call(app, "PUT", "/api/services/pg/mute", token=token)
    _ingest(app)
    one = call(app, "GET", "/api/services/pg").json()
    assert one["muted"] is True and one["events_dropped"] == 1 and one["events_total"] == 0
    assert call(app, "GET", "/api/services/unassigned").json()["muted"] is False


def test_ingest_for_a_muted_key_answers_202_with_id_zero_and_muted(env):
    app, _, token = env
    first = _ingest(app)
    assert first.status_code == 202 and first.json()["id"] > 0 and "muted" not in first.json()
    call(app, "PUT", "/api/services/pg/mute", token=token)
    r = _ingest(app)
    assert r.status_code == 202
    body = r.json()
    assert body["id"] == 0 and body["muted"] is True and body["app"] == "pg"
    assert call(app, "GET", "/api/events").json()[0]["id"] == first.json()["id"]      # nothing new stored


def test_audit_rows_hold_actor_and_id_only(env):
    app, store, token = env
    call(app, "PUT", "/api/services/pg/mute", token=token)
    call(app, "PUT", "/api/services/pg/mute", token=token)       # repeat: no second row
    call(app, "DELETE", "/api/services/pg/mute")
    rows = call(app, "GET", "/api/audit").json()
    rows = [r for r in rows if r["action"] in ("service_muted", "service_unmuted")]
    assert sorted(r["action"] for r in rows) == ["service_muted", "service_unmuted"]
    for r in rows:
        assert r["subject"] == "pg" and r["actor"].startswith("rest:") and r["detail"] == ""
        assert token not in str(r)


def test_503_when_the_write_fails_and_nothing_changes(env, monkeypatch):
    app, store, token = env

    async def boom(fn):
        raise StoreError("disk gone")
    monkeypatch.setattr(store, "transact", boom)
    r = call(app, "PUT", "/api/services/pg/mute", token=token)
    assert r.status_code == 503
    assert app.state.mutes.mutes.is_muted("pg") is False
    monkeypatch.undo()
    call(app, "PUT", "/api/services/pg/mute", token=token)
    monkeypatch.setattr(store, "transact", boom)
    assert call(app, "DELETE", "/api/services/pg/mute").status_code == 503
    assert app.state.mutes.mutes.is_muted("pg") is True


def test_with_access_off_mute_needs_no_token():
    app, store = make_app(enforce=False)
    try:
        add_service(app)
        assert call(app, "PUT", "/api/services/pg/mute").status_code == 200
    finally:
        store.close()


def test_a_deleted_service_is_unmuted_and_404s(env):
    app, _, token = env
    call(app, "PUT", "/api/services/pg/mute", token=token)
    assert call(app, "DELETE", "/api/services/pg", token=token).status_code == 200
    assert call(app, "GET", "/api/mutes").json() == {"muted": [], "dropped": {}}
    assert call(app, "PUT", "/api/services/pg/mute", token=token).status_code == 404


def test_muting_survives_a_restart(tmp_path):
    app, store = make_app(tmp_path, enforce=False)
    add_service(app)
    call(app, "PUT", "/api/services/pg/mute")
    store.close()
    app2, store2 = make_app(tmp_path, enforce=False)
    try:
        assert call(app2, "GET", "/api/services/pg").json()["muted"] is True
        assert parse_syslog(LINE.format(app="pg", n=1), default_host="h") is not None
        assert _ingest(app2).json()["muted"] is True
    finally:
        store2.close()
