"""Launcher (demo-mode task 13.2): the one place that creates processes, with fixed argument lists."""
from __future__ import annotations
import ast
import os
import subprocess
import sys
from pathlib import Path
import pytest
from demo_helpers import FakeHandle, FakeSpawner, FakeTime, make_home
from chimericmesh.demo import launcher
from chimericmesh.demo.apps.__main__ import RUNNERS
from chimericmesh.demo.launcher import (APPS_MODULE, HUB_MODULE, PopenSpawner, check_argv, demo_hub_argv,
                                        launch_samples, popen_options, sample_argv, shutdown_children)
from chimericmesh.demo.ports import DemoPorts
from chimericmesh.demo.scenario import SAMPLE_APP_IDS
PORTS = DemoPorts(41001, 41002, 41003, 41004, 41005)
LAUNCHER_SRC = Path(launcher.__file__)
def test_modules_are_the_two_fixed_names():
    assert (HUB_MODULE, APPS_MODULE) == ("chimericmesh.demo.hub", "chimericmesh.demo.apps")
def test_hub_argv_shape():
    argv = demo_hub_argv(PORTS, "http://127.0.0.1:8000/")
    assert argv[:3] == [sys.executable, "-m", HUB_MODULE]
    assert argv[3:] == ["--http-port", "41001", "--return-url=http://127.0.0.1:8000/", "--watch-stdin"]
def test_hub_argv_never_carries_an_unchecked_return_url():
    for hostile in ("http://evil.example/", "--exec", "http://127.0.0.1/\r\n-c", "", "javascript:1"):
        assert "--return-url=/" in demo_hub_argv(PORTS, hostile)
def test_sample_argv_has_the_port_flag_of_each_app():
    flags = {"orders-api": ("--syslog-port", 41002), "spooler": ("--telnet-port", 41005),
             "mail-bridge": ("--irc-port", 41004)}
    for app_id in SAMPLE_APP_IDS:
        flag, port = flags[app_id]
        assert sample_argv(app_id, PORTS) == [sys.executable, "-m", APPS_MODULE, app_id, flag, str(port)]
def test_sample_flags_match_the_apps_own_parser():
    assert set(launcher.SAMPLE_PORT_FLAGS) == set(SAMPLE_APP_IDS) == set(RUNNERS)
    for app_id, (flag, _) in RUNNERS.items():
        assert launcher.SAMPLE_PORT_FLAGS[app_id][0] == flag
def test_launcher_does_not_redefine_the_app_ids():
    assert launcher.SAMPLE_APP_IDS is SAMPLE_APP_IDS
    tree = ast.parse(LAUNCHER_SRC.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            assert node.value not in SAMPLE_APP_IDS, "app ids must come from scenario.SAMPLE_APP_IDS"
@pytest.mark.parametrize("bad", ["", "orders", "ORDERS-API", "orders-api ", "orders-api; calc", "../orders-api",
                                 "-c", "orders-api\n--syslog-port", None, 5, "demo-orders-api"])
def test_unknown_app_id_raises(bad):
    with pytest.raises(ValueError):
        sample_argv(bad, PORTS)
@pytest.mark.parametrize("bad", [0, -1, 65536, True, "41001", None, 1.5])
def test_bad_ports_raise(bad):
    with pytest.raises(ValueError):
        sample_argv("orders-api", DemoPorts(bad, bad, bad, bad, bad))
    with pytest.raises(ValueError):
        demo_hub_argv(DemoPorts(bad, 2, 3, 4, 5), "/")
def test_check_argv_accepts_only_the_fixed_shapes():
    check_argv(demo_hub_argv(PORTS, "/"))
    check_argv(sample_argv("spooler", PORTS))
    for bad in ([], ["python"], [sys.executable], [sys.executable, "-c", "print(1)"],
                [sys.executable, "-m", "os", "system"], [sys.executable, "-m", APPS_MODULE, "calc", "--irc-port", "1"],
                [sys.executable, "-m", APPS_MODULE, "spooler", "--irc-port", "1"],
                [sys.executable, "-m", APPS_MODULE, "spooler", "--telnet-port", "1; x"],
                [sys.executable, "-m", HUB_MODULE, "--evil"], [sys.executable, "-m", HUB_MODULE, "--http-port", "0"],
                [sys.executable, "-m", HUB_MODULE, "--http-port", "5", "--return-url=http://evil.example/"],
                ["cmd", "/c", "calc"], [sys.executable, "-m", HUB_MODULE, 5], "python -m x"):
        with pytest.raises(ValueError):
            check_argv(bad)  # type: ignore[arg-type]
def test_popen_options_windows(monkeypatch):
    monkeypatch.setattr(os, "name", "nt")
    opts = popen_options()
    assert opts == {"creationflags": 0x00000200 | 0x08000000}
def test_popen_options_posix(monkeypatch):
    monkeypatch.setattr(os, "name", "posix")
    assert popen_options() == {"start_new_session": True}
def test_popen_options_take_an_explicit_os_name():
    assert "creationflags" in popen_options("nt") and "start_new_session" in popen_options("posix")
class _FakePopen:
    calls: list[tuple[list[str], dict]] = []
    def __init__(self, argv, **kwargs):
        _FakePopen.calls.append((list(argv), kwargs))
        self.pid = 5150
        self.stdin = _Pipe()
        self.returncode = None
    def poll(self): return self.returncode
    def wait(self, timeout=None): return self.returncode
    def terminate(self): self.returncode = 1
    def kill(self): self.returncode = -9
class _Pipe:
    closed = False
    def close(self): self.closed = True
@pytest.fixture
def fake_popen(monkeypatch):
    _FakePopen.calls = []
    monkeypatch.setattr(launcher.subprocess, "Popen", _FakePopen)
    return _FakePopen
def test_popen_spawner_passes_fixed_options(fake_popen, tmp_path):
    home = make_home(tmp_path)
    env = {"A": "1"}
    handle = PopenSpawner().start(sample_argv("orders-api", PORTS), env, home)
    (argv, kw), = fake_popen.calls
    assert argv[0] == sys.executable and kw["env"] == env and kw["cwd"] == str(home)
    assert kw["shell"] is False and kw["close_fds"] is True
    assert kw["stdin"] == subprocess.PIPE and kw["stderr"] == subprocess.STDOUT
    assert kw["stdout"].name == str(home / "child.log")
    assert handle.pid == 5150
    assert ("creationflags" in kw) != ("start_new_session" in kw)
def test_popen_spawner_never_sets_shell_true_or_a_string_command(fake_popen, tmp_path):
    PopenSpawner().start(demo_hub_argv(PORTS, "/"), {}, make_home(tmp_path), log_name="hub.log")
    argv, kw = fake_popen.calls[0]
    assert isinstance(argv, list) and all(isinstance(a, str) for a in argv)
    assert not kw.get("shell")
def test_popen_spawner_refuses_a_foreign_argv(fake_popen, tmp_path):
    for bad in (["cmd", "/c", "calc"], [sys.executable, "-c", "print(1)"], [sys.executable, "-m", "pip", "list"]):
        with pytest.raises(ValueError):
            PopenSpawner().start(bad, {}, make_home(tmp_path))
    assert fake_popen.calls == []
@pytest.mark.parametrize("name", ["../x.log", "a/b.log", "a\\b.log", "", "x" * 80, "C:evil.log", "a\x00.log", "-x"])
def test_log_name_must_be_a_plain_file_name(fake_popen, tmp_path, name):
    with pytest.raises(ValueError):
        PopenSpawner().start(sample_argv("spooler", PORTS), {}, make_home(tmp_path), log_name=name)
    assert fake_popen.calls == []
def test_the_home_must_exist_and_hold_the_marker(fake_popen, tmp_path):
    bare = tmp_path / "bare"
    bare.mkdir()
    with pytest.raises(ValueError):
        PopenSpawner().start(sample_argv("spooler", PORTS), {}, bare)
    with pytest.raises(ValueError):
        PopenSpawner().start(sample_argv("spooler", PORTS), {}, tmp_path / "missing")
    assert fake_popen.calls == []
def test_the_handle_closes_stdin_once_and_tolerates_a_broken_pipe(fake_popen, tmp_path):
    handle = PopenSpawner().start(sample_argv("spooler", PORTS), {}, make_home(tmp_path))
    handle.close_stdin()
    handle.close_stdin()
    assert handle.poll() is None
    handle.terminate()
    assert handle.poll() == 1
def test_launch_samples_starts_all_three_with_the_same_env(tmp_path):
    spawner = FakeSpawner()
    env = {"X": "1"}
    handles = launch_samples(spawner, PORTS, env, make_home(tmp_path))
    assert [h.argv[3] for h in handles] == list(SAMPLE_APP_IDS)
    assert all(h.env == env for h in handles) and len(spawner.started) == 3
    assert len({h.pid for h in handles}) == 3
def test_launch_samples_is_all_or_nothing(tmp_path):
    spawner = FakeSpawner(fail_on_call=3)
    with pytest.raises(OSError):
        launch_samples(spawner, PORTS, {}, make_home(tmp_path))
    assert len(spawner.started) == 2
    assert all(h.poll() is not None for h in spawner.started)
def test_shutdown_closes_every_stdin_before_anything_else():
    handles = [FakeHandle([], {}, "", "stdin") for _ in range(3)]
    t = FakeTime()
    assert shutdown_children(handles, clock=t.clock, sleep=t.sleep) == []
    assert all(h.calls[0] == "close_stdin" and "terminate" not in h.calls and "kill" not in h.calls for h in handles)
def test_shutdown_escalates_to_terminate_then_kill():
    a, b, c = (FakeHandle([], {}, "", m) for m in ("stdin", "terminate", "kill"))
    t = FakeTime()
    escalated = shutdown_children([a, b, c], grace=3.0, term_wait=2.0, kill_wait=2.0, clock=t.clock, sleep=t.sleep)
    assert escalated == [b.pid, c.pid]
    assert "terminate" not in a.calls
    assert "terminate" in b.calls and "kill" not in b.calls
    assert c.calls.index("terminate") < c.calls.index("kill")
    assert all(h.poll() is not None for h in (a, b, c))
    assert 4.9 <= t.slept <= 8.0
def test_shutdown_waits_for_the_grace_period_before_terminating():
    h = FakeHandle([], {}, "", "terminate")
    t = FakeTime()
    shutdown_children([h], grace=3.0, clock=t.clock, sleep=t.sleep)
    assert t.slept >= 2.99
def test_shutdown_reports_a_child_that_survives_everything():
    h = FakeHandle([], {}, "", "never")
    t = FakeTime()
    assert shutdown_children([h], clock=t.clock, sleep=t.sleep) == [h.pid]
    assert h.calls.count("kill") == 1
def test_shutdown_of_nothing_and_of_finished_children_is_quiet():
    t = FakeTime()
    assert shutdown_children([], clock=t.clock, sleep=t.sleep) == []
    done = FakeHandle([], {}, "", "stdin")
    done.die()
    assert shutdown_children([done], clock=t.clock, sleep=t.sleep) == []
    assert "terminate" not in done.calls
def test_the_launcher_has_no_shell_true_and_no_user_input_sources():
    src = LAUNCHER_SRC.read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.keyword) and node.arg == "shell":
            assert isinstance(node.value, ast.Constant) and node.value.value is False
        if isinstance(node, ast.Attribute) and node.attr in {"environ", "getenv", "argv"}:
            raise AssertionError(f"launcher must not read {node.attr}")
    assert "os.system" not in src and "create_subprocess" not in src
def test_the_allow_list_gains_exactly_the_launcher():
    from test_no_process_spawn import ALLOWED_FILES
    assert ALLOWED_FILES == {"fsperms.py", "discovery/runner.py", "demo/launcher.py"}

