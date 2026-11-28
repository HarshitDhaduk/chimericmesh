"""The sample apps of the demo hub (demo-mode R5.4, R4.8): start all three, stop all three, report who runs.
``procs`` is what the demo scan engine reads; only apps that are still running are listed."""
from __future__ import annotations
import os
import threading
from collections.abc import Mapping
from .launcher import ChildHandle, Spawner, launch_samples, shutdown_children
from .ports import DemoPorts
from .scenario import SAMPLE_APP_IDS
class SampleSupervisor:
    def __init__(self, spawner: Spawner, ports: DemoPorts, env: Mapping[str, str],
                 home: str | os.PathLike[str]) -> None:
        self._spawner, self._ports, self._env, self._home = spawner, ports, dict(env), home
        self._handles: list[ChildHandle] = []
        self._lock = threading.Lock()
    def start(self) -> None:
        """Start every bundled sample app, or none (``launch_samples`` stops the ones already up on a failure)."""
        with self._lock:
            if self._handles:
                return
            self._handles = launch_samples(self._spawner, self._ports, self._env, self._home)
    def procs(self) -> list[tuple[int, str]]:
        """``(pid, "demo-<app_id>")`` of each sample app that is still running. Safe to call from any thread."""
        with self._lock:
            return [(h.pid, f"demo-{app_id}") for h, app_id in zip(self._handles, SAMPLE_APP_IDS)
                    if h.poll() is None]
    def stop(self) -> None:
        """Close stdin, terminate, kill, reap. Safe to repeat."""
        with self._lock:
            handles, self._handles = self._handles, []
        if handles:
            shutdown_children(handles)
