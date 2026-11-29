"""Migration ``mute:0700-service-mutes`` (demo-mode task 8.1, R3.4).

The design names the migration ``mute:0100-service-mutes``, but version 100 belongs to the services
block, so the mute module gets its own block 700-799 and the name carries 0700.
"""
from __future__ import annotations

import sqlite3

import pytest

from chimericmesh.api import build_registry
from chimericmesh.approvals.schema import register_migrations as register_approvals
from chimericmesh.connectors.schema import connectors_registry
from chimericmesh.discovery.schema import register_migrations as register_discovery
from chimericmesh.mute.schema import mute_registry
from chimericmesh.services.schema import services_registry
from chimericmesh.store import Store


def _read(store, fn):
    return store.read_sync(fn, allow_blocking=True)


def _write(store, fn):
    return store.transact_sync(fn, allow_blocking=True)


def _names(store):
    return [r[0] for r in _read(store, lambda tx: tx.all("SELECT name FROM migrations ORDER BY version"))]


def _pre_change_registry():
    """The registry exactly as ``main`` builds it, before the mute module existed."""
    registry = connectors_registry()
    register_discovery(registry)
    register_approvals(registry)
    return registry


def test_applies_on_a_fresh_store():
    store = Store.open(":memory:", registry=mute_registry())
    try:
        assert "mute:0700-service-mutes" in _names(store)
        cols = {r[1] for r in _read(store, lambda tx: tx.all("PRAGMA table_info(service_mutes)"))}
        assert cols == {"service_id", "muted_at", "actor"}
    finally:
        store.close()


def test_applies_on_a_store_at_the_services_migration(tmp_path):
    path = tmp_path / "svc.db"
    Store.open(path, registry=services_registry()).close()
    store = Store.open(path, registry=mute_registry())
    try:
        names = _names(store)
        assert names[-2:] == ["services:0100-registry", "mute:0700-service-mutes"]
    finally:
        store.close()


def test_build_registry_includes_the_mute_migration():
    assert "mute:0700-service-mutes" in [m.name for m in build_registry().migrations()]


def test_a_database_created_before_the_change_upgrades_without_losing_data(tmp_path):
    path = tmp_path / "old.db"
    old = Store.open(path, registry=_pre_change_registry())
    try:
        assert "mute:0700-service-mutes" not in _names(old)
        _write(old, lambda tx: tx.execute(
            "INSERT INTO services (id, seq, name, created_at, updated_at) VALUES ('web', 1, 'Web', 1, 1)"))
        _write(old, lambda tx: tx.execute(
            "INSERT INTO events (id, ts, source, host, app, severity, message, raw, service_id, ingested) "
            "VALUES (7, 1.0, 'syslog', 'h', 'web', 3, 'boom', '', 'web', 1.0)"))
        _write(old, lambda tx: tx.execute(
            "INSERT INTO incidents (id, host, service_id, category, signature, severity, count, first_seen, "
            "last_seen, sample) VALUES ('INC-1', 'h', 'web', 'database', 'sig', 3, 2, 1, 2, 'boom')"))
        _write(old, lambda tx: tx.execute(
            "INSERT INTO audit_log (ts, actor, action, subject, detail) VALUES (1, 'a', 'x', 'y', '')"))
        before = _read(old, lambda tx: tx.one("PRAGMA user_version")[0])
    finally:
        old.close()
    new = Store.open(path, registry=build_registry())
    try:
        assert "mute:0700-service-mutes" in _names(new)
        assert _read(new, lambda tx: tx.one("PRAGMA user_version")[0]) > before
        assert _read(new, lambda tx: tx.one("SELECT name FROM services WHERE id='web'")[0]) == "Web"
        assert _read(new, lambda tx: tx.one("SELECT message FROM events WHERE id=7")[0]) == "boom"
        assert _read(new, lambda tx: tx.one("SELECT count FROM incidents WHERE id='INC-1'")[0]) == 2
        assert _read(new, lambda tx: tx.one("SELECT COUNT(*) FROM audit_log")[0]) == 1
        assert _read(new, lambda tx: tx.one("SELECT COUNT(*) FROM service_mutes")[0]) == 0
    finally:
        new.close()


def test_reopening_applies_it_once(tmp_path):
    path = tmp_path / "x.db"
    for _ in range(3):
        Store.open(path, registry=mute_registry()).close()
    store = Store.open(path, registry=mute_registry())
    try:
        assert _names(store).count("mute:0700-service-mutes") == 1
    finally:
        store.close()


@pytest.mark.parametrize("key", ["", "x" * 41])
def test_service_id_length_is_checked(key):
    store = Store.open(":memory:", registry=mute_registry())
    try:
        with pytest.raises(sqlite3.IntegrityError):
            _write(store, lambda tx: tx.execute(
                "INSERT INTO service_mutes (service_id, muted_at, actor) VALUES (?, 1, 'a')", (key,)))
    finally:
        store.close()


def test_unassigned_is_allowed_without_a_service_row():
    store = Store.open(":memory:", registry=mute_registry())
    try:
        _write(store, lambda tx: tx.execute(
            "INSERT INTO service_mutes (service_id, muted_at, actor) VALUES ('unassigned', 1, 'a')"))
    finally:
        store.close()
