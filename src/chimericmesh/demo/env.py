"""Environment for demo children (demo-mode R4.2): built from an allow-list, never copied from the parent."""
from __future__ import annotations
import os
from collections.abc import Mapping
from pathlib import Path
import chimericmesh
from .ports import DemoPorts
ALLOWED_NAMES = (
    "PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR",
    "LANG", "LC_ALL", "PYTHONIOENCODING", "PYTHONUTF8",
)
FIXED_NAMES = (
    "CHIMERICMESH_HOME", "CHIMERICMESH_DB", "CHIMERICMESH_BIND", "CHIMERICMESH_HTTP_PORT",
    "CHIMERICMESH_SYSLOG_PORT", "CHIMERICMESH_IRC_PORT", "CHIMERICMESH_TELNET_PORT",
    "CHIMERICMESH_SYSLOG_TCP_PORT", "CHIMERICMESH_DEMO", "HOME", "USERPROFILE",
)
_INSTALLED_DIRS = ("site-packages", "dist-packages")
def code_root(package_file: str | None = None) -> str | None:
    """The directory that holds the imported ``chimericmesh`` package, or None for an installed copy."""
    root = Path(package_file or Path(chimericmesh.__file__).resolve()).parent.parent
    return None if root.name.lower() in _INSTALLED_DIRS else str(root)
def build_env(parent_env: Mapping[str, str], demo_home: str | os.PathLike[str], ports: DemoPorts, *,
              case_insensitive: bool | None = None, package_file: str | None = None) -> dict[str, str]:
    """A new environment: allow-listed names from ``parent_env`` plus the fixed demo values."""
    fold = (os.name == "nt") if case_insensitive is None else case_insensitive
    allowed = set(ALLOWED_NAMES)
    env: dict[str, str] = {}
    for name, value in parent_env.items():
        if not isinstance(name, str) or not isinstance(value, str) or "\x00" in name or "\x00" in value:
            continue
        key = name.upper() if fold else name
        if key in allowed:
            env[key] = value
    home = str(demo_home)
    env.update({
        "CHIMERICMESH_HOME": home, "CHIMERICMESH_DB": ":memory:", "CHIMERICMESH_BIND": "127.0.0.1",
        "CHIMERICMESH_HTTP_PORT": str(ports.http), "CHIMERICMESH_SYSLOG_PORT": str(ports.syslog),
        "CHIMERICMESH_IRC_PORT": str(ports.irc), "CHIMERICMESH_TELNET_PORT": str(ports.telnet),
        "CHIMERICMESH_SYSLOG_TCP_PORT": str(ports.syslog_tcp), "CHIMERICMESH_DEMO": "1",
        "HOME": home, "USERPROFILE": home,
    })
    root = code_root(package_file)
    if root is not None:
        env["PYTHONPATH"] = root
    return env

