"""Isolation and cleanup proof with real processes (demo-mode task 15; R4.1, R4.2, R4.8, R4.11, R5.7).
Every test here starts a real demo hub and the three real sample apps on free loopback ports, from a temporary
directory. The ports of the user's own hub are never used (the port guard plugin refuses them), and every pid
started here is checked, and killed by pid in ``finally`` if a test fails half way."""
from __future__ import annotations
import asyncio
import hashlib
import http.server
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
import httpx
import pytest
import chimericmesh
from demo_helpers import pid_alive
from chimericmesh.demo.config import DEMO_MARKER, HOME_PREFIX
from chimericmesh.demo.launcher import PopenSpawner
from chimericmesh.demo.supervisor import DemoSupervisor, cleanup_stale
pytestmark = [pytest.mark.slow, pytest.mark.skipif(os.environ.get("CHIMERICMESH_SKIP_BENCH") == "1",
                                                   reason="CHIMERICMESH_SKIP_BENCH=1")]
SRC_ROOT = str(Path(chimericmesh.__file__).resolve().parent.parent)
SERVICES = {"orders-api", "spooler", "mail-bridge"}
INTENT = {"X-Chimericmesh-Intent": "demo"}
def digest(root: Path) -> dict[str, str]:
    """Relative path -> sha256 for every file under ``root`` (and the directories, as empty text)."""
    out: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        out[rel] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""
    return out
def get_json(client: httpx.Client, url: str):
    r = client.get(url)
    assert r.status_code == 200, (url, r.status_code, r.text[:200])
    return r.json()
def scan(client: httpx.Client) -> dict:
    r = client.post("/api/discovery/scan")
    assert r.status_code == 202, r.text
    scan_id = r.json()["scan_id"]
    deadline = time.time() + 20
    while time.time() < deadline:
        body = get_json(client, f"/api/discovery/scans/{scan_id}")
        if body["state"] not in ("running", "pending", "queued"):
            return body
        time.sleep(0.2)
    raise AssertionError("the demo scan did not finish")
def wait_for(predicate, seconds: float, what: str):
    deadline = time.time() + seconds
    value = predicate()
    while not value and time.time() < deadline:
        time.sleep(0.25)
        value = predicate()
    assert value, f"timed out after {seconds} s waiting for {what}"
    return value
def wait_dead(pids: list[int], seconds: float) -> float:
    """Seconds until every pid is gone; raises when one is still alive after ``seconds``."""
    start = time.monotonic()
    while any(pid_alive(p) for p in pids):
        if time.monotonic() - start > seconds:
            raise AssertionError(f"still alive after {seconds} s: {[p for p in pids if pid_alive(p)]}")
        time.sleep(0.1)
    return time.monotonic() - start
def force_kill(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True, check=False)
    else:
        try:
            os.kill(pid, 9)
        except OSError:
            pass
class RecordingSpawner:
    """The real launcher; remembers the exact environment each child was started with."""
    def __init__(self) -> None:
        self.real = PopenSpawner()
        self.started: list[tuple[list[str], dict[str, str], object]] = []
    def start(self, argv, env, cwd, log_name="child.log"):
        handle = self.real.start(argv, env, cwd, log_name=log_name)
        self.started.append((list(argv), dict(env), handle))
        return handle
class LoopThread:
    """One event loop on its own thread, so the test body can use blocking HTTP while the supervisor runs."""
    def __init__(self) -> None:
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()
    def run(self, coro, timeout: float = 60.0):
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout)
    def close(self) -> None:
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(5)
class Webhook:
    """A local listener standing in for the user's webhook. Every request it gets is recorded."""
    def __init__(self) -> None:
        outer = self
        self.hits: list[str] = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                outer.hits.append(self.path)
                self.send_response(204)
                self.end_headers()
            do_GET = do_PUT = do_POST
            def log_message(self, *a):
                pass
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/hook"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
def test_a_complete_demo_leaves_the_users_data_untouched_and_nothing_running(tmp_path, monkeypatch):
    canary = tmp_path / "canary"
    (canary / "home").mkdir(parents=True)
    (canary / "home" / "admin.token").write_text("SECRET-TOKEN-CANARY-1234567890", encoding="utf-8")
    (canary / "real.db").write_bytes(b"SQLite format 3\x00 real user database canary")
    (canary / "home" / "notes.txt").write_text("keep me", encoding="utf-8")
    before = digest(canary)
    temp_root = tmp_path / "tmp"
    temp_root.mkdir()
    hook = Webhook()
    for name, value in {"HOME": canary / "home", "USERPROFILE": canary / "home", "CHIMERICMESH_HOME": canary / "home",
                        "CHIMERICMESH_DB": canary / "real.db", "CHIMERICMESH_TOKEN_FILE": canary / "home" / "admin.token",
                        "CHIMERICMESH_WEBHOOK_URL": hook.url, "CHIMERICMESH_OPERATORS": "boss",
                        "CHIMERICMESH_ALLOWED_HOSTS": "real.example"}.items():
        monkeypatch.setenv(name, str(value))
    spawner = RecordingSpawner()
    loop = LoopThread()
    supervisor = DemoSupervisor(spawner, temp_root=temp_root)
    pids: list[int] = []
    try:
        status = loop.run(supervisor.start("http://127.0.0.1:8000/#/home"))
        assert status.state == "running" and status.http_port not in (8000, 5514, 6667, 2323)
        pids.append(status.pid)
        base = f"http://127.0.0.1:{status.http_port}"
        with httpx.Client(base_url=base, timeout=10.0) as client:
            ui = get_json(client, "/api/ui-config")
            assert ui["demo"] is True and ui["token_file"] is None and ui["enforce_access"] is False
            assert ui["return_url"] == "http://127.0.0.1:8000/#/home"
            body = scan(client)
            assert body["demo"] is True and body["state"] == "done"
            suggestions = body["suggestions"]
            assert {s["app_id"] for s in suggestions} == {"demo-orders-api", "demo-spooler", "demo-mail-bridge"}
            sample_pids = [s["evidence"]["pid"] for s in suggestions]
            assert all(isinstance(p, int) and pid_alive(p) for p in sample_pids)
            pids += sample_pids
            for s in suggestions:
                r = client.post(f"/api/discovery/suggestions/{s['suggestion_id']}/accept",
                                json={"id": s["app_id"].removeprefix("demo-"), "name": s["name"], "log_paths": []})
                assert r.status_code == 201, r.text
            def every_service_has_events_and_an_incident():
                services = {s["id"]: s for s in get_json(client, "/api/services")}
                if not SERVICES <= set(services):
                    return False
                return all(services[i].get("events_total", 0) > 0 and services[i].get("open_incidents", 0) >= 1
                           for i in SERVICES)
            wait_for(every_service_has_events_and_an_incident, 40, "events and an incident for each sample app")
            assert get_json(client, "/api/stats")["total_events"] > 0
            proposals = wait_for(lambda: get_json(client, "/api/proposals"), 30, "the scripted proposal")
            assert len(proposals) == 1 and proposals[0]["status"] == "pending"
            everything = json.dumps([get_json(client, u) for u in
                                     ("/api/ui-config", "/api/stats", "/api/services", "/api/incidents", "/api/audit",
                                      "/api/events?limit=200", "/api/proposals", "/api/chat")])
        for secret in ("SECRET-TOKEN-CANARY", "real.example", str(canary), hook.url, "boss"):
            assert secret not in everything, secret
        # what each child was started with: nothing of the user's, and the demo's own values only
        assert len(spawner.started) == 1, "the real hub starts one child, the demo hub starts the samples"
        _, env, _ = spawner.started[0]
        assert env["CHIMERICMESH_DB"] == ":memory:" and env["CHIMERICMESH_DEMO"] == "1"
        assert Path(env["CHIMERICMESH_HOME"]).parent == temp_root and env["HOME"] == env["USERPROFILE"] == env["CHIMERICMESH_HOME"]
        assert not [n for n in env if n.startswith("CHIMERICMESH_")
                    and n not in ("CHIMERICMESH_HOME", "CHIMERICMESH_DB", "CHIMERICMESH_BIND", "CHIMERICMESH_DEMO",
                                  "CHIMERICMESH_HTTP_PORT", "CHIMERICMESH_SYSLOG_PORT", "CHIMERICMESH_SYSLOG_TCP_PORT",
                                  "CHIMERICMESH_IRC_PORT", "CHIMERICMESH_TELNET_PORT")]
        assert not any(str(canary) in v or hook.url in v or "SECRET-TOKEN" in v for v in env.values())
        # the same, read from the running processes themselves, when psutil is installed
        try:
            import psutil
        except ImportError:
            psutil = None
        if psutil is not None:
            for pid in pids:
                actual = psutil.Process(pid).environ()
                assert actual.get("CHIMERICMESH_DB", ":memory:") == ":memory:", pid
                assert "CHIMERICMESH_WEBHOOK_URL" not in actual and "CHIMERICMESH_TOKEN_FILE" not in actual, pid
                assert str(canary) not in " ".join(actual.values()), pid
        time.sleep(1.0)
        assert hook.hits == [], "the demo called the user's webhook"
        home = Path(env["CHIMERICMESH_HOME"])
        assert (home / DEMO_MARKER).is_file()
        loop.run(supervisor.stop())
        wait_dead(pids, 5)
        assert not home.exists(), "the demo home is removed"
        assert [p.name for p in temp_root.iterdir() if p.name.startswith(HOME_PREFIX)] == []
        assert supervisor.status().state == "off"
    finally:
        for pid in pids:
            if pid_alive(pid):
                force_kill(pid)
        loop.run(supervisor.stop())
        loop.close()
        hook.close()
    assert digest(canary) == before, "the user's files changed"
    assert not any(pid_alive(p) for p in pids)
def start_crash_parent(temp_root: Path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("CHIMERICMESH_")}
    env["PYTHONPATH"] = SRC_ROOT + os.pathsep + str(Path(__file__).resolve().parent)
    helper = Path(__file__).with_name("demo_crash_parent.py")
    proc = subprocess.Popen([sys.executable, str(helper), str(temp_root)], env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)
    box: list[str] = []
    reader = threading.Thread(target=lambda: box.append(proc.stdout.readline()), daemon=True)
    reader.start()
    reader.join(60)
    assert box and box[0].strip(), f"the stand-in hub did not report: {proc.poll()} {proc.stderr.read() if proc.poll() is not None else ''}"
    return proc, json.loads(box[0])
def test_a_hard_killed_hub_leaves_no_demo_process_and_its_home_is_cleaned_later(tmp_path):
    temp_root = tmp_path / "tmp"
    temp_root.mkdir()
    proc, info = start_crash_parent(temp_root)
    pids = [info["pid"]]
    try:
        assert info["state"] == "running"
        with httpx.Client(base_url=f"http://127.0.0.1:{info['port']}", timeout=10.0) as client:
            pids += [s["evidence"]["pid"] for s in scan(client)["suggestions"]]
        assert len(pids) == 4 and all(pid_alive(p) for p in pids)
        (home,) = [p for p in temp_root.iterdir() if p.name.startswith(HOME_PREFIX)]
        proc.kill()                                     # TerminateProcess on Windows (as taskkill /F), SIGKILL on POSIX
        proc.wait(10)
        took = wait_dead(pids, 10)
        print(f"hub and 3 sample apps gone {took:.1f} s after the kill")
        assert took <= 5.0, f"the demo hub and the samples took {took:.1f} s to end"
        # the home is left (the hub that would delete it is gone); its heartbeat stops with the hub
        assert home.is_dir() and (home / DEMO_MARKER).is_file()
        assert cleanup_stale(temp_root) == [], "a home with a fresh heartbeat is not removed"
        old = time.time() - 2 * 3600
        os.utime(home / DEMO_MARKER, (old, old))
        # A dead process can hold its log file for a moment on Windows (observed: PermissionError on hub.log), and
        # cleanup_stale tries once and leaves such a home for the next start. So wait until a later pass removes it.
        removed: list[str] = []
        def removed_later() -> bool:
            removed.extend(cleanup_stale(temp_root))
            return not home.exists()
        wait_for(removed_later, 30, "the stale demo home to be removed")
        assert removed == [home.name]
    finally:
        for pid in pids:
            if pid_alive(pid):
                force_kill(pid)
        if proc.poll() is None:
            proc.kill()
        for stream in (proc.stdout, proc.stderr):
            if stream is not None:
                stream.close()
def test_chimericmesh_demo_in_the_foreground_cleans_up_on_ctrl_c(tmp_path):
    """``python -m chimericmesh demo`` ended the way a terminal ends it: Ctrl+Break on Windows (a process in its own
    group gets no Ctrl+C), SIGINT on POSIX. The samples end and the demo home is removed."""
    import signal
    temp_root = tmp_path / "tmp"
    temp_root.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith("CHIMERICMESH_")}
    env.update(PYTHONPATH=SRC_ROOT, PYTHONUNBUFFERED="1", TEMP=str(temp_root), TMP=str(temp_root), TMPDIR=str(temp_root),
               CHIMERICMESH_WEBHOOK_URL="http://127.0.0.1:9/never")
    options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {}
    proc = subprocess.Popen([sys.executable, "-m", "chimericmesh", "demo"], env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, **options)
    pids: list[int] = []
    try:
        box: list[str] = []
        def read_url():
            for line in proc.stdout:
                if "demo is running at" in line:
                    box.append(line.split(" at ")[1].split()[0].rstrip("/"))
                    return
        reader = threading.Thread(target=read_url, daemon=True)
        reader.start()
        reader.join(60)
        assert box, "the demo did not print its address"
        with httpx.Client(base_url=box[0], timeout=10.0) as client:
            wait_for(lambda: client.get("/api/ui-config").status_code == 200, 30, "the foreground demo")
            pids += [s["evidence"]["pid"] for s in scan(client)["suggestions"]]
        assert len(pids) == 3
        (home,) = [p for p in temp_root.iterdir() if p.name.startswith(HOME_PREFIX)]
        proc.send_signal(signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGINT)
        code = proc.wait(30)
        wait_dead(pids, 5)
        assert not home.exists(), f"the demo home was left behind (exit code {code})"
        assert code == 0
    finally:
        for pid in pids:
            if pid_alive(pid):
                force_kill(pid)
        if proc.poll() is None:
            proc.kill()
            proc.wait(10)
        if proc.stdout is not None:
            proc.stdout.close()