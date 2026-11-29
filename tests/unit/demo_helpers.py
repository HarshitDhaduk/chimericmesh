"""Shared fakes for the demo launcher and supervisor tests (demo-mode task 13)."""
from __future__ import annotations
import os
from pathlib import Path
def pid_alive(pid: int) -> bool:
    """True while a process with this pid exists and has not exited."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        handle = kernel32.OpenProcess(0x1000, False, pid)      # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == 259                               # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return True
class FakeHandle:
    """A child process that never exists. ``exits_on`` decides which step of the stop ladder ends it."""
    _next_pid = 40000
    def __init__(self, argv: list[str], env: dict[str, str], cwd: str, exits_on: str = "stdin") -> None:
        FakeHandle._next_pid += 1
        self.pid = FakeHandle._next_pid
        self.argv, self.env, self.cwd = argv, env, cwd
        self.exits_on = exits_on          # "stdin", "terminate", "kill" or "never"
        self.returncode: int | None = None
        self.calls: list[str] = []
    def poll(self) -> int | None:
        return self.returncode
    def wait(self, timeout: float | None = None) -> int | None:
        self.calls.append("wait")
        return self.returncode
    def close_stdin(self) -> None:
        self.calls.append("close_stdin")
        if self.exits_on == "stdin":
            self.returncode = 0
    def terminate(self) -> None:
        self.calls.append("terminate")
        if self.exits_on == "terminate":
            self.returncode = 1
    def kill(self) -> None:
        self.calls.append("kill")
        if self.exits_on in ("terminate", "kill", "stdin"):
            self.returncode = -9
    def die(self) -> None:
        self.returncode = 1
class FakeSpawner:
    """Records every start; hands out FakeHandle objects."""
    def __init__(self, exits_on: str = "stdin", fail_on_call: int | None = None) -> None:
        self.exits_on = exits_on
        self.fail_on_call = fail_on_call
        self.started: list[FakeHandle] = []
        self.calls = 0
    def start(self, argv, env, cwd, log_name: str = "child.log") -> FakeHandle:
        self.calls += 1
        if self.fail_on_call == self.calls:
            raise OSError("fake spawn failure")
        handle = FakeHandle(list(argv), dict(env), str(cwd), self.exits_on)
        self.started.append(handle)
        return handle
class FakeTime:
    """One fake clock plus a sleep that moves it. Works from threads and from asyncio."""
    def __init__(self, start: float = 1_000.0) -> None:
        self.t = start
        self.slept = 0.0
    def clock(self) -> float:
        return self.t
    def sleep(self, seconds: float) -> None:
        self.t += seconds
        self.slept += seconds
    async def asleep(self, seconds: float) -> None:
        import asyncio
        self.sleep(seconds)
        await asyncio.sleep(0)
def make_home(tmp_path: Path, name: str = "chimericmesh-demo-test") -> Path:
    home = tmp_path / name
    home.mkdir(exist_ok=True)
    (home / ".chimericmesh-demo").write_text("demo\n", encoding="utf-8")
    return home
