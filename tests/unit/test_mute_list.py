"""The pure mute list (demo-mode task 8.1, R3.2, R3.4)."""
from __future__ import annotations

from chimericmesh.mute.mutelist import UNASSIGNED, MuteList


def test_new_list_mutes_nothing():
    m = MuteList()
    assert not m.is_muted("web") and not m.is_muted(UNASSIGNED)
    assert m.snapshot() == {"muted": [], "dropped": {}}


def test_mute_and_unmute_report_whether_state_changed():
    m = MuteList()
    assert m.mute("web", 10.0) is True
    assert m.mute("web", 20.0) is False           # idempotent, original time kept
    assert m.muted["web"] == 10.0
    assert m.unmute("web") is True
    assert m.unmute("web") is False
    assert not m.is_muted("web")


def test_drop_counts_only_while_muted():
    m = MuteList()
    assert m.drop("web") is False
    assert m.dropped["web"] == 0
    m.mute("web", 1.0)
    assert m.drop("web") is True and m.drop("web") is True
    assert m.dropped["web"] == 2
    m.unmute("web")
    assert m.drop("web") is False
    assert m.dropped["web"] == 2
    m.mute("web", 2.0)
    m.drop("web")
    assert m.dropped["web"] == 3                  # keeps counting across unmute and mute


def test_keys_are_independent_and_unassigned_is_a_key():
    m = MuteList()
    m.mute(UNASSIGNED, 1.0)
    assert m.drop(UNASSIGNED) is True
    assert m.drop("web") is False


def test_snapshot_is_sorted_and_a_copy():
    m = MuteList()
    m.mute("b", 2.0)
    m.mute("a", 1.0)
    m.drop("b")
    snap = m.snapshot()
    assert snap == {"muted": [{"service_id": "a", "muted_at": 1.0}, {"service_id": "b", "muted_at": 2.0}],
                    "dropped": {"b": 1}}
    snap["muted"].clear()
    assert m.is_muted("a")


def test_forget_removes_mute_and_counter():
    m = MuteList()
    m.mute("web", 1.0)
    m.drop("web")
    m.forget("web")
    assert not m.is_muted("web") and m.dropped["web"] == 0 and "web" not in m.snapshot()["dropped"]


def test_view_gives_flag_and_counter():
    m = MuteList()
    assert m.view("web") == (False, 0)
    m.mute("web", 1.0)
    m.drop("web")
    assert m.view("web") == (True, 1)
