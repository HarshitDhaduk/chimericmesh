"""Demo environment (demo-mode task 13.1): an allow-list, never a copy of the parent's environment."""
from __future__ import annotations
from pathlib import Path
import chimericmesh
from chimericmesh.demo.env import ALLOWED_NAMES, FIXED_NAMES, build_env
from chimericmesh.demo.ports import DemoPorts
PORTS = DemoPorts(41001, 41002, 41003, 41004, 41005)
HOSTILE = {
    "CHIMERICMESH_DB": "C:/real/mesh.db", "CHIMERICMESH_WEBHOOK_URL": "http://127.0.0.1:9/hook",
    "CHIMERICMESH_TOKEN_FILE": "C:/real/token", "CHIMERICMESH_OPERATORS": "alice:secret",
    "CHIMERICMESH_CODE_ROOT": "C:/real/code", "CHIMERICMESH_URL": "http://127.0.0.1:8000",
    "CHIMERICMESH_ALLOWED_HOSTS": "evil.example", "CHIMERICMESH_BIND": "0.0.0.0",
    "CHIMERICMESH_HOME": "C:/real/home", "CHIMERICMESH_HTTP_PORT": "8000", "CHIMERICMESH_SYSLOG_PORT": "5514",
    "CHIMERICMESH_IRC_PORT": "6667", "CHIMERICMESH_TELNET_PORT": "2323", "CHIMERICMESH_SYSLOG_TCP_PORT": "5515",
    "CHIMERICMESH_ANYTHING": "1", "PYTHONPATH": "C:/evil", "HOME": "C:/Users/real", "USERPROFILE": "C:/Users/real",
    "APPDATA": "C:/Users/real/AppData", "AWS_SECRET_ACCESS_KEY": "s3cr3t", "PATH": "C:/bin", "SYSTEMROOT": "C:/Windows",
}
def env_for(parent=None, home="HOME_DIR", **kw):
    return build_env(HOSTILE if parent is None else parent, home, PORTS, **kw)
def test_secrets_never_reach_the_child():
    env = env_for(home="C:/tmp/chimericmesh-demo-x")
    flat = " ".join(f"{k}={v}" for k, v in env.items())
    for secret in ("C:/real", "alice:secret", "s3cr3t", "127.0.0.1:9/hook", "evil.example", "C:/evil", "C:/Users/real"):
        assert secret not in flat, secret
def test_fixed_values():
    env = env_for(home="C:/tmp/chimericmesh-demo-x")
    assert env["CHIMERICMESH_HOME"] == "C:/tmp/chimericmesh-demo-x"
    assert env["CHIMERICMESH_DB"] == ":memory:"
    assert env["CHIMERICMESH_BIND"] == "127.0.0.1"
    assert env["CHIMERICMESH_DEMO"] == "1"
    assert (env["CHIMERICMESH_HTTP_PORT"], env["CHIMERICMESH_SYSLOG_PORT"], env["CHIMERICMESH_SYSLOG_TCP_PORT"],
            env["CHIMERICMESH_IRC_PORT"], env["CHIMERICMESH_TELNET_PORT"]) == ("41001", "41002", "41003", "41004", "41005")
    assert env["HOME"] == env["USERPROFILE"] == "C:/tmp/chimericmesh-demo-x"
def test_only_allow_listed_and_fixed_names_appear():
    env = env_for()
    assert set(env) <= set(ALLOWED_NAMES) | set(FIXED_NAMES) | {"PYTHONPATH"}
    assert {k for k in env if k.startswith("CHIMERICMESH_")} <= set(FIXED_NAMES)
    assert "CHIMERICMESH_ALLOWED_HOSTS" not in env and "CHIMERICMESH_OPERATORS" not in env
def test_allow_listed_names_are_copied():
    env = env_for({"PATH": "P", "SYSTEMROOT": "S", "TEMP": "T", "LANG": "C", "PYTHONUTF8": "1", "OTHER": "x"})
    assert env["PATH"] == "P" and env["SYSTEMROOT"] == "S" and env["TEMP"] == "T"
    assert env["LANG"] == "C" and env["PYTHONUTF8"] == "1" and "OTHER" not in env
def test_pythonpath_comes_from_the_package_location_not_the_parent():
    env = env_for({"PYTHONPATH": "C:/evil"}, package_file="/work/checkout/src/chimericmesh/__init__.py")
    assert Path(env["PYTHONPATH"]) == Path("/work/checkout/src")
def test_installed_package_gets_no_pythonpath():
    env = env_for({"PYTHONPATH": "C:/evil"}, package_file="/py/lib/site-packages/chimericmesh/__init__.py")
    assert "PYTHONPATH" not in env
def test_default_pythonpath_points_at_the_imported_package():
    env = env_for({})
    if "PYTHONPATH" in env:
        assert (Path(env["PYTHONPATH"]) / "chimericmesh").samefile(Path(chimericmesh.__file__).parent)
def test_windows_names_match_case_insensitively_posix_exactly():
    parent = {"Path": "P", "SystemRoot": "S", "chimericmesh_db": "x"}
    win = env_for(parent, case_insensitive=True)
    assert win["PATH"] == "P" and win["SYSTEMROOT"] == "S" and win["CHIMERICMESH_DB"] == ":memory:"
    posix = env_for(parent, case_insensitive=False)
    assert "PATH" not in posix and "SYSTEMROOT" not in posix
def test_values_with_nul_or_wrong_type_are_dropped():
    env = env_for({"PATH": "a\x00b", "TEMP": 5, "TMP": "ok"})
    assert "PATH" not in env and "TEMP" not in env and env["TMP"] == "ok"
def test_the_parent_mapping_is_not_modified():
    parent = dict(HOSTILE)
    env_for(parent)
    assert parent == HOSTILE
