"""Mute persistence: the write commits first, memory changes after (R3.4).

Every SQL statement is a string literal with ``?`` parameters. A failed write raises the store's
error and leaves the in-memory list as it was. Audit rows carry the actor and the key, nothing else.
"""
from __future__ import annotations

import weakref

from chimericmesh.services.models import ServiceChange
from chimericmesh.services.registry import ServiceRegistry
from chimericmesh.store import Store, Tx

from .models import MutesNotMigrated, UnknownKey
from .mutelist import UNASSIGNED, MuteList

_HAS_TABLE = "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'service_mutes'"
_SELECT_ALL = "SELECT service_id, muted_at FROM service_mutes"
_SERVICE_EXISTS = "SELECT 1 FROM services WHERE id = ?"
_INSERT = "INSERT OR IGNORE INTO service_mutes (service_id, muted_at, actor) VALUES (?, ?, ?)"
_DELETE = "DELETE FROM service_mutes WHERE service_id = ?"


class MuteStore:
    def __init__(self, store: Store, mutes: MuteList | None = None) -> None:
        # Weak, like the registry's: the hub holds ``gate``, and a strong store reference here would keep a
        # private ``:memory:`` store (and its writer thread) alive after the app that owns it is dropped.
        self._store_ref = weakref.ref(store)
        self.mutes = mutes if mutes is not None else MuteList()

    @classmethod
    def load(cls, store: Store) -> "MuteStore":
        """Read every stored mute once, at start. Blocks once, like the other loaders."""
        def read(tx: Tx) -> list[tuple[str, float]] | None:
            if tx.one(_HAS_TABLE) is None:
                return None
            return [(r["service_id"], float(r["muted_at"])) for r in tx.all(_SELECT_ALL)]
        rows = store.read_sync(read, allow_blocking=True)
        if rows is None:
            raise MutesNotMigrated("open the store with mute.schema.register_migrations")
        mutes = MuteList()
        for key, at in rows:
            mutes.mute(key, at)
        return cls(store, mutes)

    @property
    def _store(self) -> Store:
        store = self._store_ref()
        if store is None:
            raise RuntimeError("the mute store was used after its store was dropped")
        return store

    def attach(self, registry: ServiceRegistry) -> None:
        """Deleting a service removes its mute row in the same transaction, then its memory entry."""
        registry.subscribe(on_service_deleted=self._on_deleted, after_commit=self._after_commit, name="mute")

    @staticmethod
    def _on_deleted(tx: Tx, change: ServiceChange) -> None:
        tx.execute(_DELETE, (change.service_id,))

    def _after_commit(self, change: ServiceChange) -> None:
        if change.kind == "service_deleted":
            self.mutes.forget(change.service_id)

    async def mute(self, key: str, actor: str) -> bool:
        """True when this call changed the state. Raises ``UnknownKey`` or the store's error."""
        now = float(self._store.now())

        def work(tx: Tx) -> bool:
            if key != UNASSIGNED and tx.one(_SERVICE_EXISTS, (key,)) is None:
                raise UnknownKey(key)
            if tx.execute(_INSERT, (key, now, actor)).rowcount != 1:
                return False
            self._store.audit.append_tx(tx, actor, "service_muted", key, service_id=key)
            return True
        changed = await self._store.transact(work)
        self.mutes.mute(key, now)
        return changed

    async def unmute(self, key: str, actor: str) -> bool:
        def work(tx: Tx) -> bool:
            if key != UNASSIGNED and tx.one(_SERVICE_EXISTS, (key,)) is None:
                raise UnknownKey(key)
            if tx.execute(_DELETE, (key,)).rowcount != 1:
                return False
            self._store.audit.append_tx(tx, actor, "service_unmuted", key, service_id=key)
            return True
        changed = await self._store.transact(work)
        self.mutes.unmute(key)
        return changed

    def gate(self, event) -> bool:
        """The ``Hub.gate`` callable: True means drop. One dict lookup on the hot path."""
        return self.mutes.drop(event.service_id or UNASSIGNED)
