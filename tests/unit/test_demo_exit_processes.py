"""Real processes (demo exit): after "Exit demo" the real hub says the demo is off and every demo process (hub,
sample apps and their launcher descendants) is gone within 5 seconds. Everything runs on free loopback ports with a
temporary home; every pid started here is tracked and killed by pid in ``finally``."""
from __future__ import annotations
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
import httpx
import pytest
import chimericmesh
from chimericmesh.demo.ports import pick_ports
SRC_ROOT = str(Path(chimericmesh.__file__).resolve().parent.parent)
INTENT = {"X-Chimericmesh-Intent": "demo"}
BOUND = 5.0
def _tree(pid: int, psutil) -> list[int]:
    try:
        return [pid] + [c.pid for c in psutil.Process(pid).children(recursive=True)]
    except psutil.Error:
        return []
def _alive(pid: int, psutil) -> bool:
    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.Error:
        return False
def test_exit_demo_ends_status_and_every_demo_process_within_5_seconds():
    psutil = pytest.importorskip("psutil")
    root = Path(tempfile.mkdtemp(prefix="cm-demo-exit-"))
    ports = pick_ports()
    env = {k: v for k, v in os.environ.items() if not k.startswith("CHIMERICMESH_") and k != "PYTHONPATH"}
    env.update(PYTHONPATH=SRC_ROOT, CHIMERICMESH_HOME=str(root / "home"), CHIMERICMESH_DB=str(root / "real.db"),
               CHIMERICMESH_HTTP_PORT=str(ports.http), CHIMERICMESH_SYSLOG_PORT=str(ports.syslog),
               CHIMERICMESH_SYSLOG_TCP_PORT=str(ports.syslog_tcp), CHIMERICMESH_IRC_PORT=str(ports.irc),
               CHIMERICMESH_TELNET_PORT=str(ports.telnet))
    mine: list[int] = []
    log = open(root / "real.log", "wb")
    real = subprocess.Popen([sys.executable, "-m", "chimericmesh"], env=env, stdout=log, stderr=log, cwd=str(root))
    mine.append(real.pid)
    try:
        client = httpx.Client(base_url=f"http://127.0.0.1:{ports.http}", timeout=10)
        deadline = time.monotonic() + 30
        while True:
            try:
                client.get("/api/demo/status")
                break
            except httpx.HTTPError:
                assert time.monotonic() < deadline and real.poll() is None, "the real hub did not start"
                time.sleep(0.2)
        state = client.post("/api/demo/start", headers=INTENT).json()
        deadline = time.monotonic() + 30
        while state["state"] != "running":
            assert time.monotonic() < deadline, state
            time.sleep(0.25)
            state = client.get("/api/demo/status").json()
        time.sleep(2.0)                                   # the sample apps are up
        pids = _tree(state["pid"], psutil)
        mine.extend(pids)
        assert len(pids) >= 4, f"expected the demo hub and three sample apps, got {pids}"
        started = time.monotonic()
        reply = httpx.post(f"http://127.0.0.1:{state['http_port']}/api/demo/exit", headers=INTENT, timeout=10)
        assert reply.status_code == 200
        off_at, gone_at = None, None
        while time.monotonic() - started < BOUND + 5:
            now = time.monotonic() - started
            if off_at is None and client.get("/api/demo/status").json()["state"] == "off":
                off_at = now
            if gone_at is None and not [p for p in pids if _alive(p, psutil)]:
                gone_at = now
            if off_at is not None and gone_at is not None:
                break
            time.sleep(0.05)
        assert off_at is not None and off_at < BOUND, f"status still not off after {BOUND} s (off_at={off_at})"
        assert gone_at is not None and gone_at < BOUND, f"demo processes still alive: {[p for p in pids if _alive(p, psutil)]}"
    finally:
        for pid in mine:
            if _alive(pid, psutil):
                try:
                    psutil.Process(pid).kill()
                except psutil.Error:
                    pass
        log.close()
        shutil.rmtree(root, ignore_errors=True)