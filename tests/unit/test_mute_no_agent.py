"""Mute is not reachable by an agent (demo-mode task 9, R3.8): tool list, agent routes, route owners."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from chimericmesh import mcp_server
from route_owners import OWNERS

SRC = Path(__file__).resolve().parents[2] / "src" / "chimericmesh"
HERE = Path(__file__).resolve().parent

MUTE_ROUTES = {("PUT", "/api/services/{service_id}/mute"), ("DELETE", "/api/services/{service_id}/mute"),
               ("GET", "/api/mutes")}


def test_the_mcp_tool_list_has_no_mute_tool():
    names = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert len(names) == 17
    assert not [n for n in names if "mute" in n]
    assert "mute" not in (SRC / "mcp_server.py").read_text(encoding="utf-8").lower()


def test_agent_code_and_golden_wiring_do_not_mention_mute():
    for path in (SRC / "agent").glob("*.py"):
        assert "mute" not in path.read_text(encoding="utf-8").lower(), path.name
    assert "mute" not in (HERE / "golden_agent_wiring.json").read_text(encoding="utf-8").lower()
    json.loads((HERE / "golden_agent_wiring.json").read_text(encoding="utf-8"))


def test_route_owners_lists_the_mute_routes_under_mute():
    for route in MUTE_ROUTES:
        assert OWNERS.get(route) == "mute", route
    assert not [r for r, o in OWNERS.items() if o == "agent-loop" and "mute" in r[1]]
