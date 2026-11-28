"""Mute persistence: write, then apply (demo-mode task 8.2, R3.4)."""
from __future__ import annotations

import asyncio

import pytest

from chimericmesh.hub import Hub
from chimericmesh.mute.schema import mute_registry
from chimericmesh.mute.store import MuteStore, UnknownKey
from chimericmesh.services.models import ServiceFields
from chimericmesh.services.registry import ServiceRegistry
from chimericmesh.store import Store, StoreError


@pytest.fixture
def store(tmp_path):
    s = Store.open(tmp_path / "m.db", registry=mute_registry())
    yield s
    s.close()


def _make_service(registry, sid="web"):
    asyncio.run(registry.create_service(ServiceFields(id=sid, name=sid.title()), actor="t"))


def test_mute_persists_across_a_reopen(tmp_path):
    path = tmp_path / "p.db"
    s1 = Store.open(path, registry=mute_registry())
    registry = ServiceRegistry.load(s1, state=Hub(store=s1))
    _make_service(registry)
    ms = MuteStore.load(s1)
    assert asyncio.run(ms.mute("web", "tester")) is True
    assert asyncio.run(ms.mute("unassigned", "tester")) is True
    s1.close()
    s2 = Store.open(path, registry=mute_registry())
    try:
        again = MuteStore.load(s2)
        assert again.mutes.is_muted("web") and again.mutes.is_muted("unassigned")
        assert not again.mutes.is_muted("other")
    finally:
        s2.close()


def test_unmute_removes_the_row(store):
    ms = MuteStore.load(store)
    asyncio.run(ms.mute("unassigned", "a"))
    assert asyncio.run(ms.unmute("unassigned", "a")) is True
    assert asyncio.run(ms.unmute("unassigned", "a")) is False
    assert not MuteStore.load(store).mutes.is_muted("unassigned")


def test_repeat_calls_change_nothing_and_write_one_audit_row_each_for_real_changes(store):
    ms = MuteStore.load(store)
    assert asyncio.run(ms.mute("unassigned", "a")) is True
    assert asyncio.run(ms.mute("unassigned", "b")) is False
    asyncio.run(ms.unmute("unassigned", "c"))
    asyncio.run(ms.unmute("unassigned", "c"))
    rows = asyncio.run(store.audit.read(limit=50))
    got = sorted((r["action"], r["actor"], r["subject"], r["detail"]) for r in rows)
    assert got == [("service_muted", "a", "unassigned", ""), ("service_unmuted", "c", "unassigned", "")]


def test_unknown_service_raises_and_writes_nothing(store):
    ms = MuteStore.load(store)
    with pytest.raises(UnknownKey):
        asyncio.run(ms.mute("ghost", "a"))
    assert not ms.mutes.is_muted("ghost")
    assert asyncio.run(store.audit.read(limit=10)) == []


def test_a_failing_write_leaves_memory_unchanged_and_raises(store, monkeypatch):
    ms = MuteStore.load(store)
    asyncio.run(ms.mute("unassigned", "a"))

    async def boom(fn):
        raise StoreError("disk gone")
    monkeypatch.setattr(store, "transact", boom)
    with pytest.raises(StoreError):
        asyncio.run(ms.unmute("unassigned", "a"))
    assert ms.mutes.is_muted("unassigned")              # unmute failed: still muted


def test_failing_mute_of_a_new_key_does_not_mute(store, monkeypatch):
    ms = MuteStore.load(store)

    async def boom(fn):
        raise StoreError("disk gone")
    monkeypatch.setattr(store, "transact", boom)
    with pytest.raises(StoreError):
        asyncio.run(ms.mute("unassigned", "a"))
    assert not ms.mutes.is_muted("unassigned")


def test_deleting_a_service_removes_its_mute_in_the_same_transaction(store):
    registry = ServiceRegistry.load(store, state=Hub(store=store))
    ms = MuteStore.load(store)
    ms.attach(registry)
    _make_service(registry)
    asyncio.run(ms.mute("web", "a"))
    ms.mutes.drop("web")
    asyncio.run(registry.delete_service("web", actor="t"))
    assert not ms.mutes.is_muted("web") and ms.mutes.dropped["web"] == 0
    assert not MuteStore.load(store).mutes.is_muted("web")
    rows = store.read_sync(lambda tx: tx.all("SELECT * FROM service_mutes"), allow_blocking=True)
    assert rows == []


def test_deleting_another_service_keeps_the_mute(store):
    registry = ServiceRegistry.load(store, state=Hub(store=store))
    ms = MuteStore.load(store)
    ms.attach(registry)
    _make_service(registry, "web")
    _make_service(registry, "db")
    asyncio.run(ms.mute("web", "a"))
    asyncio.run(registry.delete_service("db", actor="t"))
    assert ms.mutes.is_muted("web")
