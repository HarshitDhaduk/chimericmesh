"""The in-memory mute set and drop counters. Pure: no I/O, loop thread only (R3.2)."""
from __future__ import annotations

from collections import Counter

UNASSIGNED = "unassigned"


class MuteList:
    """Muted keys (service id or ``unassigned``) with their start time, and a drop count per key.

    The counter holds only a number: no message text and no sample of a dropped event.
    """

    def __init__(self) -> None:
        self.muted: dict[str, float] = {}
        self.dropped: Counter[str] = Counter()

    def is_muted(self, key: str) -> bool:
        return key in self.muted

    def drop(self, key: str) -> bool:
        """Count one event for ``key`` when it is muted. Returns whether the event must be dropped."""
        if key not in self.muted:
            return False
        self.dropped[key] += 1
        return True

    def mute(self, key: str, now: float) -> bool:
        """Returns False when the key was already muted (the first time is kept)."""
        if key in self.muted:
            return False
        self.muted[key] = float(now)
        return True

    def unmute(self, key: str) -> bool:
        return self.muted.pop(key, None) is not None

    def forget(self, key: str) -> None:
        """A deleted service leaves no mute and no counter."""
        self.muted.pop(key, None)
        self.dropped.pop(key, None)

    def view(self, key: str) -> tuple[bool, int]:
        return key in self.muted, self.dropped.get(key, 0)

    def snapshot(self) -> dict:
        return {
            "muted": [{"service_id": k, "muted_at": t} for k, t in sorted(self.muted.items())],
            "dropped": {k: n for k, n in sorted(self.dropped.items()) if n},
        }
