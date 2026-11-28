"""The demo supervisor of the real hub (demo-mode R4.1, R4.7, R4.8, R4.9).

One demo at a time. ``start`` makes a temporary home, picks five free loopback ports, starts the demo hub through
the launcher and waits until ``/api/ui-config`` of that hub says ``demo: true``. The demo hub starts the sample
apps itself. There is no expiry timer (D11): the demo runs until ``stop``, ``aclose`` (hub shutdown), the child
ending on its own, or the death of this process, which the child sees as end-of-file on its standard input.
"""
from __future__ import annotations
import asyncio
import json
import os
import shutil
import tempfile
import time
import urllib.request
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from .. import fsperms
from .config import DEMO_MARKER, HOME_PREFIX
from .env import build_env
from .launcher import ChildHandle, Spawner, demo_hub_argv, shutdown_children
from .ports import DemoPorts, pick_ports
MIN_RESTART_GAP = 2.0          # seconds between a stop and the next start (answer 429 before that)
READY_TIMEOUT = 20.0
READY_INTERVAL = 0.25
STALE_AFTER = 3600.0           # a marked home whose marker (the heartbeat) was not touched this long is abandoned
class DemoState(str, Enum):
    OFF = "off"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    FAILED = "failed"
class TooSoon(RuntimeError):
    """A start came less than ``MIN_RESTART_GAP`` seconds after the last stop."""
    def __init__(self, retry_after: float) -> None:
        super().__init__("the demo was stopped a moment ago")
        self.retry_after = retry_after
class DemoFailed(RuntimeError):
    """The demo hub did not become ready (or was stopped while starting). Nothing is left running."""
@dataclass(frozen=True)
class DemoStatus:
    state: str
    http_port: int | None = None
    url: str | None = None
    pid: int | None = None
    error: str | None = None
def probe_ui_config(port: int) -> bool:
    """True when the hub on ``127.0.0.1:<port>`` answers ``/api/ui-config`` with ``demo: true``."""
    if type(port) is not int or not 1 <= port <= 65535:
        return False
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ui-config", timeout=1.0) as reply:  # noqa: S310
            body = json.loads(reply.read(65536).decode("utf-8", "replace"))
    except (OSError, ValueError):
        return False
    return isinstance(body, dict) and body.get("demo") is True
async def _probe(port: int) -> bool:
    return await asyncio.to_thread(probe_ui_config, port)
def make_demo_home(temp_root: Path) -> Path:
    """A new owner-only directory under ``temp_root`` with the marker file."""
    home = Path(tempfile.mkdtemp(prefix=HOME_PREFIX, dir=str(temp_root)))
    fsperms.secure_dir(home)
    (home / DEMO_MARKER).write_text("chimericmesh demo home\n", encoding="utf-8")
    return home
def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except (OSError, ValueError):
        return False
    return path.resolve() != root.resolve()
def remove_home(path: str | os.PathLike[str], temp_root: str | os.PathLike[str], *,
                sleep: Callable[[float], object] = time.sleep, tries: int = 5) -> bool:
    """Delete a demo home. Only a real directory directly inside ``temp_root`` whose name starts with the demo
    prefix and that holds the marker is touched; links inside it are removed, never followed. The marker goes
    last, so a home that could not be emptied (a log file still open on Windows) stays recognisable."""
    home, root = Path(path), Path(temp_root)
    try:
        if (home.is_symlink() or not home.is_dir() or not home.name.startswith(HOME_PREFIX)
                or not _inside(home, root) or home.resolve().parent != root.resolve()
                or not (home / DEMO_MARKER).is_file()):
            return False
    except OSError:
        return False
    for attempt in range(max(1, tries)):
        left = False
        try:
            entries = list(home.iterdir())
        except OSError:
            return False
        for entry in entries:
            if entry.name == DEMO_MARKER:
                continue
            try:
                if entry.is_dir() and not entry.is_symlink():
                    shutil.rmtree(entry)
                else:
                    entry.unlink()
            except OSError:
                left = True
        if not left:
            try:
                (home / DEMO_MARKER).unlink()
                home.rmdir()
                return True
            except OSError:
                pass
        if attempt + 1 < tries:
            sleep(0.1)
    return False
def cleanup_stale(temp_root: str | os.PathLike[str], *, wall_clock: Callable[[], float] = time.time,
                  max_age: float = STALE_AFTER, keep: Path | None = None) -> list[str]:
    """Remove demo homes that carry the marker and whose heartbeat is older than ``max_age`` seconds.
    The heartbeat is the marker's modification time. The running demo hub touches it every ``HEARTBEAT_INTERVAL``
    seconds (demo/watch.py), so a demo that has run for days is kept, and one whose hub died goes quiet and is
    removed at a later start."""
    root = Path(temp_root)
    removed: list[str] = []
    try:
        entries = sorted(root.iterdir())
    except OSError:
        return removed
    now = wall_clock()
    for entry in entries:
        try:
            if (not entry.name.startswith(HOME_PREFIX) or entry.is_symlink() or not entry.is_dir()
                    or (keep is not None and entry == keep) or not (entry / DEMO_MARKER).is_file()
                    or now - (entry / DEMO_MARKER).stat().st_mtime <= max_age):
                continue
        except OSError:
            continue
        if remove_home(entry, root, tries=1):
            removed.append(entry.name)
    return removed
class DemoSupervisor:
    """Owns at most one demo hub process. All state changes happen under one lock."""
    def __init__(self, spawner: Spawner, *, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], object] = time.sleep,
                 async_sleep: Callable[[float], Awaitable[object]] = asyncio.sleep,
                 ready: Callable[[int], Awaitable[bool]] = _probe,
                 ports_picker: Callable[[], DemoPorts] = pick_ports,
                 parent_env: Callable[[], Mapping[str, str]] = lambda: os.environ,
                 temp_root: str | os.PathLike[str] | None = None,
                 wall_clock: Callable[[], float] = time.time, watch_interval: float = 0.25) -> None:
        self._spawner = spawner
        self._clock, self._sleep, self._async_sleep = clock, sleep, async_sleep
        self._ready, self._pick_ports, self._parent_env = ready, ports_picker, parent_env
        self._temp_root = Path(temp_root) if temp_root is not None else Path(tempfile.gettempdir())
        self._wall_clock, self._watch_interval = wall_clock, watch_interval
        self._lock = asyncio.Lock()
        self._state = DemoState.OFF
        self._handle: ChildHandle | None = None
        self._home: Path | None = None
        self._ports: DemoPorts | None = None
        self._watcher: asyncio.Task[None] | None = None
        self._last_stop: float | None = None
        self._stop_requested = False
        self._error: str | None = None
    def status(self) -> DemoStatus:
        running = self._state in (DemoState.STARTING, DemoState.RUNNING, DemoState.STOPPING)
        port = self._ports.http if running and self._ports is not None else None
        return DemoStatus(
            state=self._state.value, http_port=port,
            url=f"http://127.0.0.1:{port}/" if port is not None else None,
            pid=self._handle.pid if running and self._handle is not None else None,
            error=self._error if self._state is DemoState.FAILED else None)
    async def start(self, return_url: str = "/") -> DemoStatus:
        """Start the demo, or return the status of the one that is starting or running."""
        if self._state in (DemoState.STARTING, DemoState.RUNNING):
            return self.status()
        async with self._lock:
            if self._state in (DemoState.STARTING, DemoState.RUNNING):
                return self.status()
            if self._last_stop is not None:
                wait = MIN_RESTART_GAP - (self._clock() - self._last_stop)
                if wait > 0:
                    raise TooSoon(wait)
            self._stop_requested = False
            self._error = None
            self._state = DemoState.STARTING
            try:
                await self._launch(return_url)
            except BaseException:
                if self._state is DemoState.STARTING:
                    self._state = DemoState.FAILED
                    self._error = self._error or "the demo could not start"
                raise
            return self.status()
    async def _launch(self, return_url: str) -> None:
        try:
            ports = self._pick_ports()
        except BaseException:
            self._state = DemoState.OFF
            raise
        cleanup_stale(self._temp_root, wall_clock=self._wall_clock)
        home = make_demo_home(self._temp_root)
        self._ports, self._home, self._handle = ports, home, None
        try:
            env = build_env(self._parent_env(), home, ports)
            handle = self._spawner.start(demo_hub_argv(ports, return_url), env, home, log_name="hub.log")
        except Exception as exc:
            await self._cleanup(None, home)
            self._fail(f"the demo hub could not be started ({type(exc).__name__})")
            raise DemoFailed(self._error) from exc
        self._handle = handle
        reason = await self._wait_ready(handle, ports.http)
        if reason is not None:
            await self._cleanup(handle, home)
            self._fail(reason, off=self._stop_requested)
            raise DemoFailed(reason)
        self._state = DemoState.RUNNING
        self._watcher = asyncio.create_task(self._watch(handle), name="demo-watch")
    def _fail(self, reason: str, off: bool = False) -> None:
        self._error = reason
        self._state = DemoState.OFF if off else DemoState.FAILED
        self._last_stop = self._clock()
        self._handle = self._home = self._ports = None
    async def _wait_ready(self, handle: ChildHandle, port: int) -> str | None:
        deadline = self._clock() + READY_TIMEOUT
        while True:
            if self._stop_requested:
                return "the demo was stopped while it was starting"
            if handle.poll() is not None:
                return "the demo hub ended before it was ready"
            if await self._ready(port):
                return None
            if self._clock() >= deadline:
                return "the demo hub was not ready in time"
            await self._async_sleep(READY_INTERVAL)
    async def _cleanup(self, handle: ChildHandle | None, home: Path | None) -> None:
        """Stop the child (stdin, terminate, kill, reap), then delete the home."""
        if handle is not None:
            await asyncio.to_thread(shutdown_children, [handle], clock=self._clock, sleep=self._sleep)
        if home is not None:
            await asyncio.to_thread(remove_home, home, self._temp_root, sleep=self._sleep)
    async def _watch(self, handle: ChildHandle) -> None:
        while handle.poll() is None:
            await asyncio.sleep(self._watch_interval)
        async with self._lock:
            if self._handle is not handle or self._state is not DemoState.RUNNING:
                return
            await self._finish()
    async def _finish(self) -> None:
        self._state = DemoState.STOPPING
        handle, home = self._handle, self._home
        await self._cleanup(handle, home)
        self._handle = self._home = self._ports = None
        self._watcher = None
        self._state = DemoState.OFF
        self._last_stop = self._clock()
    async def stop(self) -> DemoStatus:
        """Stop the demo hub (which ends the sample apps) and remove the home. Safe to call at any time."""
        if self._state in (DemoState.OFF, DemoState.FAILED) and not self._lock.locked():
            return self.status()
        self._stop_requested = True
        async with self._lock:
            watcher = self._watcher
            if watcher is not None and watcher is not asyncio.current_task():
                watcher.cancel()
            self._watcher = None
            if self._state is DemoState.RUNNING:
                await self._finish()
            return self.status()
    async def aclose(self) -> None:
        """Hub shutdown: stop a running demo."""
        await self.stop()
