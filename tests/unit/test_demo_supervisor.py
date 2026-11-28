"""Supervisor state machine (demo-mode task 13.3), with a fake spawner, a fake clock and fake readiness."""
from __future__ import annotations
import asyncio
import http.server
import os
import sys
import threading
import time
from pathlib import Path
import pytest
from demo_helpers import FakeSpawner, FakeTime, make_home
from chimericmesh.demo.watch import HEARTBEAT_INTERVAL, start_heartbeat
from chimericmesh.demo import supervisor as sup_mod
from chimericmesh.demo.config import DEMO_MARKER, HOME_PREFIX
from chimericmesh.demo.launcher import HUB_MODULE
from chimericmesh.demo.ports import NoFreePorts
from chimericmesh.demo.supervisor import (DemoFailed, DemoState, DemoSupervisor, TooSoon, cleanup_stale,
                                          probe_ui_config, remove_home)
HOSTILE = {"CHIMERICMESH_DB": "C:/real/mesh.db", "CHIMERICMESH_WEBHOOK_URL": "http://127.0.0.1:9/hook",
           "CHIMERICMESH_TOKEN_FILE": "C:/real/token", "PATH": "P", "HOME": "C:/real/home"}
@pytest.fixture(autouse=True)
def _no_acl_tools(monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(sup_mod.fsperms, "secure_dir", lambda path, **kw: calls.append(str(path)) or True)
    return calls
class Rig:
    def __init__(self, tmp_path: Path, **kw) -> None:
        self.time = FakeTime()
        self.spawner = kw.pop("spawner", None) or FakeSpawner()
        self.temp_root = tmp_path / "tmp"
        self.temp_root.mkdir(exist_ok=True)
        self.ready_calls: list[int] = []
        self.ready_answer = kw.pop("ready_answer", True)
        self.sup = DemoSupervisor(
            self.spawner, clock=self.time.clock, sleep=self.time.sleep, async_sleep=self.time.asleep,
            ready=self._ready, parent_env=lambda: dict(HOSTILE), temp_root=self.temp_root,
            wall_clock=lambda: time.time(), watch_interval=0.01, **kw)
    async def _ready(self, port: int) -> bool:
        self.ready_calls.append(port)
        return self.ready_answer if isinstance(self.ready_answer, bool) else self.ready_answer(port)
    def homes(self) -> list[Path]:
        return sorted(p for p in self.temp_root.iterdir())
def run(coro):
    return asyncio.run(coro)
def test_start_launches_the_demo_hub_with_a_clean_environment(tmp_path):
    rig = Rig(tmp_path)
    async def go():
        status = await rig.sup.start("http://127.0.0.1:8000/")
        assert status.state == "running" and status.http_port == rig.ready_calls[0]
        assert status.url == f"http://127.0.0.1:{status.http_port}/"
        await rig.sup.aclose()
    run(go())
    (child,) = rig.spawner.started
    assert child.argv[:3] == [sys.executable, "-m", HUB_MODULE]
    assert "--return-url=http://127.0.0.1:8000/" in child.argv and "--watch-stdin" in child.argv
    assert child.env["CHIMERICMESH_DB"] == ":memory:" and child.env["CHIMERICMESH_DEMO"] == "1"
    assert "C:/real" not in " ".join(child.env.values())
    assert "CHIMERICMESH_WEBHOOK_URL" not in child.env and "CHIMERICMESH_TOKEN_FILE" not in child.env
    assert Path(child.cwd).name.startswith(HOME_PREFIX)
    assert child.env["CHIMERICMESH_HOME"] == child.cwd and child.env["HOME"] == child.cwd
def test_the_home_has_the_marker_and_owner_only_rights(tmp_path, _no_acl_tools):
    rig = Rig(tmp_path)
    seen: dict[str, bool] = {}
    async def go():
        await rig.sup.start()
        (home,) = rig.homes()
        seen["marker"] = (home / DEMO_MARKER).is_file()
        seen["inside_temp"] = home.parent == rig.temp_root
        await rig.sup.stop()
    run(go())
    assert seen == {"marker": True, "inside_temp": True}
    assert len(_no_acl_tools) == 1 and Path(_no_acl_tools[0]).name.startswith(HOME_PREFIX)
def test_the_demo_gets_five_free_ports_and_never_the_users_ports(tmp_path):
    rig = Rig(tmp_path)
    run(rig.sup.start())
    env = rig.spawner.started[0].env
    ports = [int(env[k]) for k in ("CHIMERICMESH_HTTP_PORT", "CHIMERICMESH_SYSLOG_PORT", "CHIMERICMESH_SYSLOG_TCP_PORT",
                                   "CHIMERICMESH_IRC_PORT", "CHIMERICMESH_TELNET_PORT")]
    assert len(set(ports)) == 5 and not set(ports) & {8000, 5514, 6667, 2323}
    assert env["CHIMERICMESH_BIND"] == "127.0.0.1"
def test_double_start_returns_the_running_status_and_starts_once(tmp_path):
    rig = Rig(tmp_path)
    async def go():
        first = await rig.sup.start()
        second = await rig.sup.start()
        assert second == first and second.state == "running"
        await rig.sup.stop()
    run(go())
    assert len(rig.spawner.started) == 1 and len(rig.ready_calls) >= 1
def test_concurrent_starts_start_one_demo(tmp_path):
    rig = Rig(tmp_path)
    async def go():
        a, b, c = await asyncio.gather(rig.sup.start(), rig.sup.start(), rig.sup.start())
        assert {a.state, b.state, c.state} <= {"starting", "running"}
        await rig.sup.stop()
    run(go())
    assert len(rig.spawner.started) == 1
def test_start_again_within_two_seconds_of_a_stop_is_too_soon(tmp_path):
    rig = Rig(tmp_path)
    async def go():
        await rig.sup.start()
        await rig.sup.stop()
        rig.time.sleep(0.5)
        with pytest.raises(TooSoon) as info:
            await rig.sup.start()
        assert 0 < info.value.retry_after <= 2.0
        rig.time.sleep(2.0)
        again = await rig.sup.start()
        assert again.state == "running"
        await rig.sup.stop()
    run(go())
    assert len(rig.spawner.started) == 2
def test_start_after_stop_uses_a_new_home_and_new_ports(tmp_path):
    rig = Rig(tmp_path)
    async def go():
        await rig.sup.start()
        await rig.sup.stop()
        rig.time.sleep(5)
        await rig.sup.start()
        await rig.sup.stop()
    run(go())
    first, second = rig.spawner.started
    assert first.cwd != second.cwd
    assert rig.homes() == [], "both homes are removed"
def test_failed_readiness_kills_the_child_and_removes_the_home(tmp_path):
    rig = Rig(tmp_path, ready_answer=False, spawner=FakeSpawner(exits_on="kill"))
    async def go():
        with pytest.raises(DemoFailed):
            await rig.sup.start()
        status = rig.sup.status()
        assert status.state == "failed" and status.error
    run(go())
    (child,) = rig.spawner.started
    assert child.poll() is not None and "kill" in child.calls
    assert rig.homes() == []
    assert 19.5 <= rig.time.slept <= 40, "polls for about 20 seconds, no more"
def test_a_child_that_exits_during_readiness_fails_fast(tmp_path):
    spawner = FakeSpawner()
    rig = Rig(tmp_path, spawner=spawner, ready_answer=lambda port: spawner.started[0].die() or False)
    with pytest.raises(DemoFailed):
        run(rig.sup.start())
    assert rig.time.slept < 5 and rig.homes() == []
def test_a_spawn_error_cleans_up_and_reports_failure(tmp_path):
    rig = Rig(tmp_path, spawner=FakeSpawner(fail_on_call=1))
    async def go():
        with pytest.raises(DemoFailed):
            await rig.sup.start()
        assert rig.sup.status().state == "failed"
        rig.time.sleep(3)
        rig.spawner.fail_on_call = None
        assert (await rig.sup.start()).state == "running"
        await rig.sup.stop()
    run(go())
    assert rig.homes() == []
def test_no_free_ports_creates_no_home_and_no_child(tmp_path):
    def broke(*a, **k):
        raise NoFreePorts("none")
    rig = Rig(tmp_path, ports_picker=broke)
    with pytest.raises(NoFreePorts):
        run(rig.sup.start())
    assert rig.spawner.started == [] and rig.homes() == []
    assert rig.sup.status().state == "off"
@pytest.mark.parametrize("mode,expected", [
    ("stdin", ["close_stdin"]),
    ("terminate", ["close_stdin", "terminate"]),
    ("kill", ["close_stdin", "terminate", "kill"]),
])
def test_stop_order_is_close_stdin_then_terminate_then_kill(tmp_path, mode, expected):
    rig = Rig(tmp_path, spawner=FakeSpawner(exits_on=mode))
    async def go():
        await rig.sup.start()
        await rig.sup.stop()
        assert rig.sup.status().state == "off"
    run(go())
    (child,) = rig.spawner.started
    assert [c for c in child.calls if c != "wait"] == expected
    assert child.poll() is not None
    assert rig.homes() == []
def test_stop_waits_three_seconds_for_stdin_and_two_for_terminate(tmp_path):
    rig = Rig(tmp_path, spawner=FakeSpawner(exits_on="kill"))
    async def go():
        await rig.sup.start()
        before = rig.time.slept
        await rig.sup.stop()
        return rig.time.slept - before
    waited = run(go())
    assert 5.0 <= waited <= 8.0
def test_stop_when_off_is_quiet_and_repeatable(tmp_path):
    rig = Rig(tmp_path)
    async def go():
        assert (await rig.sup.stop()).state == "off"
        await rig.sup.start()
        await rig.sup.stop()
        assert (await rig.sup.stop()).state == "off"
    run(go())
    assert len(rig.spawner.started) == 1
def test_there_is_no_expiry_timer(tmp_path):
    rig = Rig(tmp_path)
    async def go():
        await rig.sup.start()
        rig.time.sleep(24 * 3600)
        await asyncio.sleep(0.05)
        status = rig.sup.status()
        assert status.state == "running"
        await rig.sup.stop()
    run(go())
    (child,) = rig.spawner.started
    assert child.calls.count("close_stdin") == 1, "only the final stop closed the pipe"
    assert not hasattr(DemoSupervisor, "expires_at")
    assert "expires" not in rig.sup.status().__dict__
def test_aclose_stops_a_running_demo_and_is_safe_when_off(tmp_path):
    rig = Rig(tmp_path)
    async def go():
        await rig.sup.aclose()
        await rig.sup.start()
        await rig.sup.aclose()
        assert rig.sup.status().state == "off"
    run(go())
    (child,) = rig.spawner.started
    assert child.poll() is not None and rig.homes() == []
def test_a_child_that_dies_on_its_own_moves_the_demo_to_off_and_removes_the_home(tmp_path):
    rig = Rig(tmp_path)
    async def go():
        await rig.sup.start()
        rig.spawner.started[0].die()
        for _ in range(100):
            if rig.sup.status().state == "off":
                break
            await asyncio.sleep(0.02)
        assert rig.sup.status().state == "off"
    run(go())
    assert rig.homes() == []
def test_stop_during_start_ends_the_start_and_leaves_nothing(tmp_path):
    rig = Rig(tmp_path)
    gate = {"calls": 0}
    async def go():
        async def slow_ready(port: int) -> bool:
            gate["calls"] += 1
            await asyncio.sleep(0.01)
            return False
        rig.sup._ready = slow_ready
        starter = asyncio.create_task(rig.sup.start())
        await asyncio.sleep(0.05)
        assert rig.sup.status().state == "starting"
        stopped = await rig.sup.stop()
        assert stopped.state == "off"
        with pytest.raises(DemoFailed):
            await starter
    run(go())
    assert rig.spawner.started[0].poll() is not None and rig.homes() == []
def test_remove_home_needs_the_marker_the_prefix_and_a_place_inside_temp(tmp_path):
    root = tmp_path / "tmp"
    root.mkdir()
    ok = root / f"{HOME_PREFIX}ok"
    ok.mkdir()
    (ok / DEMO_MARKER).write_text("x")
    (ok / "hub.log").write_text("log")
    (ok / "sub").mkdir()
    (ok / "sub" / "f").write_text("1")
    nomarker = root / f"{HOME_PREFIX}nomarker"
    nomarker.mkdir()
    (nomarker / "keep.txt").write_text("1")
    badname = root / "important"
    badname.mkdir()
    (badname / DEMO_MARKER).write_text("x")
    (badname / "keep.txt").write_text("1")
    outside = tmp_path / "elsewhere" / f"{HOME_PREFIX}out"
    outside.mkdir(parents=True)
    (outside / DEMO_MARKER).write_text("x")
    (outside / "keep.txt").write_text("1")
    assert remove_home(ok, root) is True and not ok.exists()
    assert remove_home(nomarker, root) is False and (nomarker / "keep.txt").exists()
    assert remove_home(badname, root) is False and (badname / "keep.txt").exists()
    assert remove_home(outside, root) is False and (outside / "keep.txt").exists()
    assert remove_home(root, root) is False and root.exists()
    assert remove_home(root / f"{HOME_PREFIX}missing", root) is False
    assert remove_home(tmp_path, root) is False and tmp_path.exists()
def test_remove_home_does_not_follow_a_link_out_of_the_home(tmp_path):
    root = tmp_path / "tmp"
    root.mkdir()
    precious = tmp_path / "precious"
    precious.mkdir()
    (precious / "data.txt").write_text("keep")
    home = root / f"{HOME_PREFIX}link"
    home.mkdir()
    (home / DEMO_MARKER).write_text("x")
    try:
        os.symlink(precious, home / "link", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not available here")
    remove_home(home, root)
    assert (precious / "data.txt").read_text() == "keep"
def test_cleanup_stale_removes_only_old_marked_demo_homes(tmp_path):
    root = tmp_path / "tmp"
    root.mkdir()
    def make(name: str, marker: bool, age: float) -> Path:
        d = root / name
        d.mkdir()
        (d / "hub.log").write_text("x")
        if marker:
            (d / DEMO_MARKER).write_text("x")
        stamp = time.time() - age
        if marker:
            os.utime(d / DEMO_MARKER, (stamp, stamp))   # the heartbeat is the marker's modification time
        os.utime(d, (stamp, stamp))
        return d
    old = make(f"{HOME_PREFIX}old", True, 2 * 3600)
    young = make(f"{HOME_PREFIX}young", True, 600)
    unmarked = make(f"{HOME_PREFIX}unmarked", False, 5 * 3600)
    foreign = make("other-old", True, 5 * 3600)
    (root / f"{HOME_PREFIX}afile").write_text("x")
    removed = cleanup_stale(root, wall_clock=time.time)
    assert removed == [old.name]
    assert not old.exists() and young.exists() and unmarked.exists() and foreign.exists()
def test_cleanup_keeps_an_old_home_whose_heartbeat_is_fresh(tmp_path):
    root = tmp_path / "tmp"
    root.mkdir()
    live = root / f"{HOME_PREFIX}live"
    live.mkdir()
    marker = live / DEMO_MARKER
    marker.write_text("x")
    old = time.time() - 30 * 3600           # created a day ago: the demo has no time limit
    os.utime(live, (old, old))
    os.utime(marker, (time.time() - 90, time.time() - 90))
    assert cleanup_stale(root, wall_clock=time.time) == []
    assert live.exists()
    os.utime(marker, (time.time() - 2 * 3600, time.time() - 2 * 3600))
    assert cleanup_stale(root, wall_clock=time.time) == [live.name]
    assert not live.exists()

def test_the_stale_bound_is_far_above_the_heartbeat_interval():
    assert sup_mod.STALE_AFTER >= 10 * HEARTBEAT_INTERVAL

def test_heartbeat_touches_the_marker_until_stopped(tmp_path):
    home = make_home(tmp_path)
    marker = home / DEMO_MARKER
    os.utime(marker, (1.0, 1.0))
    stop = threading.Event()
    thread = start_heartbeat(home, stop, interval=0.05)
    deadline = time.time() + 5
    while marker.stat().st_mtime < time.time() - 5 and time.time() < deadline:
        time.sleep(0.02)
    assert marker.stat().st_mtime > time.time() - 5
    stop.set()
    thread.join(2)
    assert not thread.is_alive()
    os.utime(marker, (1.0, 1.0))
    time.sleep(0.15)
    assert marker.stat().st_mtime == 1.0, "no touch after stop"

def test_heartbeat_survives_a_missing_marker(tmp_path):
    stop = threading.Event()
    thread = start_heartbeat(tmp_path / "gone", stop, interval=0.01)
    time.sleep(0.05)
    assert thread.is_alive()
    stop.set()
    thread.join(2)

def test_start_cleans_stale_homes_but_not_its_own(tmp_path):
    rig = Rig(tmp_path)
    stale = rig.temp_root / f"{HOME_PREFIX}stale"
    stale.mkdir()
    (stale / DEMO_MARKER).write_text("x")
    old = time.time() - 7200
    os.utime(stale / DEMO_MARKER, (old, old))
    os.utime(stale, (old, old))
    async def go():
        await rig.sup.start()
        assert not stale.exists() and len(rig.homes()) == 1
        await rig.sup.stop()
    run(go())
def test_probe_ui_config_reads_the_demo_flag_from_a_local_server():
    answers = {"body": b'{"demo": true, "return_url": "/"}'}
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200 if self.path == "/api/ui-config" else 404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(answers["body"])
        def log_message(self, *a):
            pass
    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        assert probe_ui_config(port) is True
        answers["body"] = b'{"demo": false}'
        assert probe_ui_config(port) is False
        answers["body"] = b"not json"
        assert probe_ui_config(port) is False
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
    assert probe_ui_config(port) is False
def test_probe_only_talks_to_the_given_loopback_port():
    src = Path(sup_mod.__file__).read_text(encoding="utf-8")
    assert "127.0.0.1" in src and "8000" not in src
def test_state_names():
    assert [s.value for s in DemoState] == ["off", "starting", "running", "stopping", "failed"]
