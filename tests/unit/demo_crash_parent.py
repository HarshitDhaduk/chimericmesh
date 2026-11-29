"""Stand-in for the real hub in the crash test: starts one demo with the real launcher, prints where it is as one
JSON line, and then waits until it is killed. Not a test (the name does not start with ``test_``)."""
from __future__ import annotations
import asyncio
import json
import sys
from chimericmesh.demo.launcher import PopenSpawner
from chimericmesh.demo.supervisor import DemoSupervisor
async def main(temp_root: str) -> None:
    supervisor = DemoSupervisor(PopenSpawner(), temp_root=temp_root)
    status = await supervisor.start()
    print(json.dumps({"state": status.state, "port": status.http_port, "pid": status.pid}), flush=True)
    await asyncio.sleep(3600)
if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
