"""The one place that creates processes for the demo (demo-mode R4.3, R4.4, R4.8).

Only two kinds of child exist: the demo hub and one bundled sample app. Their argument lists are built here
from integers and an id checked against ``SAMPLE_APP_IDS``, and ``check_argv`` repeats the check at the spawn
point, so nothing that came from a request, a file or the environment can become an argument. ``shell`` is never
true, the command is always a list, and the environment is whatever the caller built with ``demo.env``.

Lifetime: every child gets ``stdin=PIPE`` and the parent never writes to it. A child reads its standard input and
exits at end-of-file, which happens when the parent closes the pipe or dies (on Windows after ``taskkill /F`` and
on POSIX after ``kill -9``, because the operating system closes the handles of a dead process).
"""
from __future__ import annotations
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Protocol
from .config import DEMO_MARKER, validate_return_url
from .ports import DemoPorts
from .scenario import SAMPLE_APP_IDS
HUB_MODULE = "chimericmesh.demo.hub"
APPS_MODULE = "chimericmesh.demo.apps"
MODULES = (HUB_MODULE, APPS_MODULE)
# One entry per id of SAMPLE_APP_IDS, in that order: (flag of the app, attribute of DemoPorts).
# tests/unit/test_demo_launcher.py compares this table with the app's own argument parser.
SAMPLE_PORT_FLAGS: dict[str, tuple[str, str]] = dict(zip(
    SAMPLE_APP_IDS, (("--syslog-port", "syslog"), ("--telnet-port", "telnet"), ("--irc-port", "irc")), strict=True))
_CREATE_NEW_PROCESS_GROUP = 0x00000200
_CREATE_NO_WINDOW = 0x08000000
_LOG_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_RETURN_URL_PREFIX = "--return-url="
class ChildHandle(Protocol):
    """What the supervisors need from a running child."""
    pid: int
    def poll(self) -> int | None: ...
    def wait(self, timeout: float | None = None) -> int | None: ...
    def close_stdin(self) -> None: ...
    def terminate(self) -> None: ...
    def kill(self) -> None: ...
class Spawner(Protocol):
    def start(self, argv: Sequence[str], env: Mapping[str, str], cwd: str | os.PathLike[str],
              log_name: str = "child.log") -> ChildHandle: ...
def _port(value: object) -> int:
    if type(value) is not int or not 1 <= value <= 65535:
        raise ValueError("a port must be an integer from 1 to 65535")
    return value
def demo_hub_argv(ports: DemoPorts, return_url: str) -> list[str]:
    """``python -m chimericmesh.demo.hub``; the return URL is replaced by ``/`` unless it is loopback http."""
    return [sys.executable, "-m", HUB_MODULE, "--http-port", str(_port(ports.http)),
            _RETURN_URL_PREFIX + validate_return_url(return_url), "--watch-stdin"]
def sample_argv(app_id: str, ports: DemoPorts) -> list[str]:
    """``python -m chimericmesh.demo.apps <app_id> <port flag>`` for one bundled sample app."""
    if not isinstance(app_id, str) or app_id not in SAMPLE_APP_IDS:
        raise ValueError("not a bundled sample app")
    flag, attribute = SAMPLE_PORT_FLAGS[app_id]
    return [sys.executable, "-m", APPS_MODULE, app_id, flag, str(_port(getattr(ports, attribute)))]
def _is_port_text(text: object) -> bool:
    return isinstance(text, str) and text.isascii() and text.isdigit() and 1 <= int(text) <= 65535
def check_argv(argv: object) -> None:
    """Raise ``ValueError`` unless ``argv`` is exactly one of the two fixed shapes."""
    if not isinstance(argv, (list, tuple)) or len(argv) < 3 or not all(isinstance(a, str) for a in argv):
        raise ValueError("argument list must be a list of text")
    if argv[0] != sys.executable or argv[1] != "-m" or argv[2] not in MODULES:
        raise ValueError("only the bundled demo modules may be started")
    if argv[2] == HUB_MODULE:
        ok = (len(argv) == 7 and argv[3] == "--http-port" and _is_port_text(argv[4])
              and argv[5].startswith(_RETURN_URL_PREFIX)
              and validate_return_url(argv[5][len(_RETURN_URL_PREFIX):]) == argv[5][len(_RETURN_URL_PREFIX):]
              and argv[6] == "--watch-stdin")
    else:
        ok = (len(argv) == 6 and argv[3] in SAMPLE_APP_IDS and argv[4] == SAMPLE_PORT_FLAGS[argv[3]][0]
              and _is_port_text(argv[5]))
    if not ok:
        raise ValueError("argument list is not one of the fixed demo shapes")
def popen_options(os_name: str | None = None) -> dict[str, object]:
    """Platform options: a new process group without a console window on Windows, a new session elsewhere."""
    if (os.name if os_name is None else os_name) == "nt":
        return {"creationflags": _CREATE_NEW_PROCESS_GROUP | _CREATE_NO_WINDOW}
    return {"start_new_session": True}
class PopenHandle:
    """A started child. Every method is safe to call on a child that already ended."""
    def __init__(self, process: subprocess.Popen[bytes]) -> None:
        self._process = process
        self.pid = int(process.pid)
    def poll(self) -> int | None:
        return self._process.poll()
    def wait(self, timeout: float | None = None) -> int | None:
        try:
            return self._process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            return None
    def close_stdin(self) -> None:
        stream = self._process.stdin
        if stream is None:
            return
        try:
            stream.close()
        except OSError:
            pass                    # the child is already gone; end-of-file has happened anyway
    def terminate(self) -> None:
        try:
            self._process.terminate()
        except OSError:
            pass
    def kill(self) -> None:
        try:
            self._process.kill()
        except OSError:
            pass
class PopenSpawner:
    """Starts a fixed-shape child with ``stdin`` as a pipe that is never written, output in a log file of the home."""
    def start(self, argv: Sequence[str], env: Mapping[str, str], cwd: str | os.PathLike[str],
              log_name: str = "child.log") -> PopenHandle:
        check_argv(list(argv))
        if not isinstance(log_name, str) or not _LOG_NAME.match(log_name):
            raise ValueError("log name must be a plain file name")
        home = Path(cwd)
        if not (home / DEMO_MARKER).is_file():
            raise ValueError("the working directory is not a demo home")
        with open(home / log_name, "ab") as log:
            process = subprocess.Popen(
                list(argv), env=dict(env), cwd=str(home), stdin=subprocess.PIPE, stdout=log,
                stderr=subprocess.STDOUT, shell=False, close_fds=True, **popen_options())
        return PopenHandle(process)
def launch_samples(spawner: Spawner, ports: DemoPorts, env: Mapping[str, str],
                   home: str | os.PathLike[str]) -> list[ChildHandle]:
    """Start all bundled sample apps, or none: when one fails to start the ones already started are stopped."""
    handles: list[ChildHandle] = []
    try:
        for app_id in SAMPLE_APP_IDS:
            handles.append(spawner.start(sample_argv(app_id, ports), env, home, log_name=f"{app_id}.log"))
    except BaseException:
        shutdown_children(handles, grace=1.0, term_wait=1.0, kill_wait=1.0)
        raise
    return handles
def shutdown_children(handles: Sequence[ChildHandle], *, grace: float = 3.0, term_wait: float = 2.0,
                      kill_wait: float = 2.0, clock: Callable[[], float] = time.monotonic,
                      sleep: Callable[[float], object] = time.sleep, interval: float = 0.05) -> list[int]:
    """Close every stdin, wait ``grace``, terminate what is left, wait ``term_wait``, kill the rest, reap all.
    Returns the pids that needed ``terminate`` (a clean end through stdin returns an empty list)."""
    live = [h for h in handles if h.poll() is None]
    for handle in live:
        handle.close_stdin()
    live = _wait_until_gone(live, grace, clock, sleep, interval)
    escalated = [h.pid for h in live]
    for handle in live:
        handle.terminate()
    live = _wait_until_gone(live, term_wait, clock, sleep, interval)
    for handle in live:
        handle.kill()
    _wait_until_gone(live, kill_wait, clock, sleep, interval)
    for handle in handles:
        handle.wait(0.5)                    # reap: the return code is collected, no zombie stays
    return escalated
def _wait_until_gone(handles: Sequence[ChildHandle], seconds: float, clock: Callable[[], float],
                     sleep: Callable[[float], object], interval: float) -> list[ChildHandle]:
    deadline = clock() + seconds
    live = [h for h in handles if h.poll() is None]
    while live and clock() < deadline:
        sleep(min(interval, max(0.0, deadline - clock())))
        live = [h for h in live if h.poll() is None]
    return live
