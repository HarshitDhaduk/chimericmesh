"""The `chimericmesh` command: argument dispatch (demo-mode task 6; R2.1 to R2.4).

`main(argv)` only picks a path. Each path is a module function, replaced here by a recorder, so no server starts.
"""
from __future__ import annotations
import pytest
import chimericmesh
import chimericmesh.__main__ as entry
@pytest.fixture
def paths(monkeypatch):
    calls: list[tuple] = []
    for name in ("start", "run_mcp", "run_demo", "run_demo_hub"):
        monkeypatch.setattr(entry, name, lambda *a, _n=name: calls.append((_n, *a)))
    return calls
@pytest.mark.parametrize("argv", [[], ["start"]])
def test_no_argument_and_start_call_the_start_path(paths, argv):
    entry.main(argv)
    assert paths == [("start",)]
def test_token_rotate_is_unchanged(paths, monkeypatch):
    monkeypatch.setattr(entry, "rotate_token", lambda: 0)
    with pytest.raises(SystemExit) as info:
        entry.main(["token", "--rotate"])
    assert info.value.code == 0
    assert paths == []
def test_mcp_calls_the_mcp_run(paths):
    entry.main(["mcp"])
    assert paths == [("run_mcp",)]
def test_demo_calls_its_stub(paths):
    entry.main(["demo"])
    assert paths == [("run_demo",)]
def test_demo_hub_calls_its_stub_with_the_rest_of_the_arguments(paths):
    entry.main(["demo-hub", "--return-url", "http://127.0.0.1:8000/#/home"])
    assert paths == [("run_demo_hub", ["--return-url", "http://127.0.0.1:8000/#/home"])]
def test_version_prints_name_and_version_and_exits_0(paths, capsys):
    with pytest.raises(SystemExit) as info:
        entry.main(["--version"])
    assert info.value.code == 0
    assert capsys.readouterr().out == f"chimericmesh {chimericmesh.__version__}\n"
    assert paths == []
def test_help_lists_the_public_subcommands_and_hides_demo_hub(paths, capsys):
    with pytest.raises(SystemExit) as info:
        entry.main(["--help"])
    assert info.value.code == 0
    out = capsys.readouterr().out
    for word in ("start", "token --rotate", "mcp", "demo", "--version", "--help"):
        assert word in out, word
    assert "demo-hub" not in out
    assert paths == []
@pytest.mark.parametrize("argv", [["token"], ["token", "--bogus"], ["bogus"], ["start", "x"], ["--version", "x"],
                                  ["mcp", "x"], ["demo", "x"], ["demo-hub-x"], ["--rotate"]])
def test_unknown_or_malformed_arguments_print_usage_to_stderr_and_exit_2(paths, capsys, argv):
    with pytest.raises(SystemExit) as info:
        entry.main(argv)
    assert info.value.code == 2
    out = capsys.readouterr()
    assert "usage" in out.err.lower() and out.out == ""
    assert "demo-hub" not in out.err
    assert paths == []
def test_run_demo_runs_the_foreground_demo_and_exits_with_its_code(monkeypatch):
    import chimericmesh.demo.hub as demo_hub
    calls = []
    monkeypatch.setattr(demo_hub, "run_foreground", lambda: calls.append("fg") or 0)
    entry.run_demo()
    assert calls == ["fg"]
    monkeypatch.setattr(demo_hub, "run_foreground", lambda: 3)
    with pytest.raises(SystemExit) as info:
        entry.run_demo()
    assert info.value.code == 3
def test_run_demo_hub_runs_the_child_entry_with_the_arguments(monkeypatch):
    import chimericmesh.demo.hub as demo_hub
    seen = []
    monkeypatch.setattr(demo_hub, "run_child", lambda args: seen.append(args) or 2)
    with pytest.raises(SystemExit) as info:
        entry.run_demo_hub(["--http-port", "41001"])
    assert info.value.code == 2 and seen == [["--http-port", "41001"]]
def test_the_stub_message_is_gone():
    import inspect
    assert not hasattr(entry, "NO_DEMO") and "not installed" not in inspect.getsource(entry)
def test_run_mcp_runs_the_stdio_server(monkeypatch):
    import chimericmesh.mcp_server as server
    ran = []
    monkeypatch.setattr(server.mcp, "run", lambda *a, **kw: ran.append(1))
    entry.run_mcp()
    assert ran == [1]
@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("CHIMERICMESH_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CHIMERICMESH_DB", str(tmp_path / "db" / "m.db"))
    monkeypatch.delenv("CHIMERICMESH_TOKEN_FILE", raising=False)
@pytest.fixture
def no_server(monkeypatch):
    monkeypatch.setattr(entry.MeshServer, "run", lambda self, *a, **kw: self.config.app.state.store.close())
def test_start_prints_the_running_line_before_the_token_line(home, no_server, monkeypatch, capsys):
    monkeypatch.setenv("CHIMERICMESH_HTTP_PORT", "18123")
    monkeypatch.delenv("CHIMERICMESH_BIND", raising=False)
    entry.main(["start"])
    lines = capsys.readouterr().out.splitlines()
    running = "ChimericMesh is running at http://127.0.0.1:18123  (Home page: Try the demo)"
    assert running in lines
    token = next(i for i, line in enumerate(lines) if line.startswith("admin token file:"))
    assert lines.index(running) < token
def test_start_with_the_default_port_names_port_8000(home, no_server, monkeypatch, capsys):
    monkeypatch.delenv("CHIMERICMESH_HTTP_PORT", raising=False)
    monkeypatch.delenv("CHIMERICMESH_BIND", raising=False)
    entry.main([])
    assert "ChimericMesh is running at http://127.0.0.1:8000  (Home page: Try the demo)" in capsys.readouterr().out
def test_the_running_line_is_not_printed_when_startup_fails(tmp_path, monkeypatch, capsys):
    path = tmp_path / "bad.db"
    path.write_bytes(b"not a database" * 20)
    monkeypatch.setenv("CHIMERICMESH_DB", str(path))
    with pytest.raises(SystemExit) as info:
        entry.main([])
    assert info.value.code == 2
    assert "is running" not in capsys.readouterr().out
