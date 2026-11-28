"""Real processes (demo-mode task 13.2): stop reaps every child, restart works, and a hard-killed parent leaves
no child behind. Children are only the bundled sample apps on free loopback ports; every pid started here is
tracked and cleaned up by pid in ``finally``."""
from __future__ import annotations
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
import pytest
import chimericmesh
from demo_helpers import make_home, pid_alive
from chimericmesh.demo.env import build_env
from chimericmesh.demo.launcher import PopenSpawner, launch_samples, shutdown_children
from chimericmesh.demo.ports import pick_ports
SRC_ROOT = str(Path(chimericmesh.__file__).resolve().parent.parent)
def force_kill(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True, check=False)
    else:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
def wait_dead(pids: list[int], seconds: float) -> list[int]:
    deadline = time.monotonic() + seconds
    alive = list(pids)
    while alive and time.monotonic() < deadline:
        alive = [p for p in alive if pid_alive(p)]
        if alive:
            time.sleep(0.1)
    return alive
@pytest.fixture
def started():
    pids: list[int] = []
    yield pids
    for pid in pids:
        if pid_alive(pid):
            force_kill(pid)
def launch(tmp_path, started, name="chimericmesh-demo-test"):
    home = make_home(tmp_path, name)
    ports = pick_ports()
    env = build_env(os.environ, home, ports)
    handles = launch_samples(PopenSpawner(), ports, env, home)
    started.extend(h.pid for h in handles)
    return handles
def test_stop_ends_and_reaps_every_child_through_stdin_alone(tmp_path, started):
    handles = launch(tmp_path, started)
    time.sleep(1.0)
    assert all(h.poll() is None for h in handles), "sample apps must still be running before the stop"
    escalated = shutdown_children(handles)
    assert escalated == [], "closing stdin must be enough; no terminate or kill was needed"
    assert all(h.poll() is not None for h in handles), "every child is reaped (return code known)"
    assert wait_dead([h.pid for h in handles], 3) == []
def test_start_after_stop_works(tmp_path, started):
    first = launch(tmp_path, started)
    time.sleep(0.5)
    shutdown_children(first)
    second = launch(tmp_path, started, "chimericmesh-demo-second")
    time.sleep(0.5)
    assert len(second) == 3 and all(h.poll() is None for h in second)
    assert shutdown_children(second) == []
    assert wait_dead(started, 3) == []
def test_a_child_that_ignores_stdin_is_terminated_and_reaped(tmp_path, started):
    """Simulates a stuck child: the stop ladder must still end and reap it."""
    home = make_home(tmp_path)
    ports = pick_ports()
    env = build_env(os.environ, home, ports)
    handles = launch_samples(PopenSpawner(), ports, env, home)
    started.extend(h.pid for h in handles)
    time.sleep(0.5)
    for h in handles:
        h.close_stdin = lambda: None  # type: ignore[method-assign]  # pretend the pipe was never closed
    escalated = shutdown_children(handles, grace=0.3, term_wait=3.0, kill_wait=3.0)
    assert sorted(escalated) == sorted(h.pid for h in handles)
    assert all(h.poll() is not None for h in handles)
    assert wait_dead(started, 3) == []
PARENT = """
import json, os, sys, time
from chimericmesh.demo.env import build_env
from chimericmesh.demo.launcher import PopenSpawner, launch_samples
from chimericmesh.demo.ports import pick_ports
home = sys.argv[1]
ports = pick_ports()
env = build_env(os.environ, home, ports)
handles = launch_samples(PopenSpawner(), ports, env, home)
print(json.dumps([h.pid for h in handles]), flush=True)
time.sleep(120)
"""
def test_parent_hard_kill_leaves_no_child_running(tmp_path, started):
    home = make_home(tmp_path)
    script = tmp_path / "parent.py"
    script.write_text(PARENT, encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": SRC_ROOT}
    parent = subprocess.Popen([sys.executable, str(script), str(home)], stdout=subprocess.PIPE, env=env)
    try:
        line = parent.stdout.readline()
        children = json.loads(line)
        started.extend(children)
        assert len(children) == 3
        time.sleep(1.0)
        assert all(pid_alive(p) for p in children)
        force_kill(parent.pid)          # taskkill /F on Windows, SIGKILL elsewhere: no cleanup code runs
        parent.wait(timeout=10)
        survivors = wait_dead(children, 10)
        assert survivors == [], f"children still running after the parent was killed: {survivors}"
    finally:
        if parent.poll() is None:
            force_kill(parent.pid)
            parent.wait(timeout=10)
        parent.stdout.close()

