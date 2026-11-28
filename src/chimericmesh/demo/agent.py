"""The demo agent (demo-mode R7.3): one proposal, so a visitor can practise Approve and Deny.
It waits for the first open incident, asks the hub for one proposal through the same method the REST route uses,
and ends. It never completes the proposal and never decides it. It exists only in the demo hub."""
from __future__ import annotations
import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any
log = logging.getLogger("chimericmesh.demo")
ACTION = "Add a retry with backoff to the caller"
DETAILS = "Demo proposal. Approve or deny it to see what happens."
POLL_SECONDS = 1.0
MAX_WAIT_SECONDS = 120.0
async def run_demo_agent(hub: Any, *, poll: float = POLL_SECONDS, max_wait: float = MAX_WAIT_SECONDS,
                         sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
                         clock: Callable[[], float] = time.monotonic) -> None:
    """Poll ``hub.incidents(status="open")`` until one exists (at most ``max_wait`` seconds), then propose once."""
    deadline = clock() + max_wait
    while clock() < deadline:
        try:
            found = list(hub.incidents(status="open"))
        except Exception:  # noqa: BLE001 - a busy store must not end the agent
            log.warning("demo agent: could not read incidents")
            found = []
        if found:
            try:
                await hub.create_proposal(found[0].id, ACTION, DETAILS)
            except Exception:  # noqa: BLE001
                log.warning("demo agent: could not create the proposal")
            return
        await sleep(poll)
