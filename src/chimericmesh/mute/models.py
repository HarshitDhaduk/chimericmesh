"""Mute errors."""
from __future__ import annotations


class UnknownKey(Exception):
    """The key is neither a service id nor ``unassigned`` (REST 404)."""

    def __init__(self, key: str) -> None:
        self.key = key
        super().__init__(f"unknown service {key!r}")


class MutesNotMigrated(Exception):
    """The store has no ``service_mutes`` table: mute stays off, like approvals without their tables."""
