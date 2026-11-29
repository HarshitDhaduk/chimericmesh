"""Mute: silence a service without deleting it. Dropped events are counted and nothing else.

This file imports no web framework; ``mute.routes`` is imported by ``api.py`` only.
"""
from __future__ import annotations

from .models import MutesNotMigrated, UnknownKey
from .mutelist import UNASSIGNED, MuteList

__all__ = ["UNASSIGNED", "MuteList", "MutesNotMigrated", "UnknownKey"]
