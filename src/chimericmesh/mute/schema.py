"""Migration ``mute:0700-service-mutes``: the only table this module adds.

The design text says ``0100``, but version 100 is the services block, so mute has its own block 700-799.
The key has no foreign key: ``unassigned`` is not a service row. Deleting a service removes its row
through a services subscription, in the same transaction.
"""
from __future__ import annotations

from chimericmesh.services.schema import services_registry
from chimericmesh.store.migrations import MigrationRegistry

MUTES_DDL: tuple[str, ...] = (
    """CREATE TABLE service_mutes (
  service_id TEXT PRIMARY KEY CHECK (length(service_id) BETWEEN 1 AND 40),
  muted_at   REAL NOT NULL,
  actor      TEXT NOT NULL
)""",
)


def register_migrations(registry: MigrationRegistry) -> None:
    registry.register("mute", 700, "mute:0700-service-mutes", MUTES_DDL)


def mute_registry() -> MigrationRegistry:
    """Core, services and mute migrations."""
    registry = services_registry()
    register_migrations(registry)
    return registry
