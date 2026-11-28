"""F5 (demo-mode R1.7): where the admin token file is, and that the page is told the same absolute path.

Rule: CHIMERICMESH_TOKEN_FILE if set, else <home>/admin.token, with <home> = CHIMERICMESH_HOME if set, else
~/.chimericmesh for the account that runs the hub. No test names a real user path.
"""
from __future__ import annotations
import asyncio
import os
from pathlib import Path
import httpx
import pytest
from approvals_helpers import collect_garbage  # noqa: F401  (autouse: frees apps and their stores)
from chimericmesh.api import build_registry, create_app
from chimericmesh.hub import Hub
from chimericmesh.services.token import resolve_token_path
from chimericmesh.store import Store
from chimericmesh.store.config import resolve_home
BASE = "http://127.0.0.1:8000"
ENV_NAMES = ("CHIMERICMESH_HOME", "CHIMERICMESH_TOKEN_FILE", "CHIMERICMESH_DB", "HOME", "USERPROFILE")
@pytest.fixture
def account(tmp_path, monkeypatch):
    """The hub account's home is a temporary directory, and no variable of the rule is inherited."""
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    acct = tmp_path / "account"
    acct.mkdir()
    monkeypatch.setenv("HOME", str(acct))
    monkeypatch.setenv("USERPROFILE", str(acct))
    return acct
def derived(env: dict) -> Path:
    return resolve_token_path(env, Path(resolve_home(env)))
def test_home_only(tmp_path):
    home = tmp_path / "h"
    assert derived({"CHIMERICMESH_HOME": str(home)}) == Path(os.path.abspath(home)) / "admin.token"
def test_token_file_only_wins_over_the_default_home(account, tmp_path):
    f = tmp_path / "elsewhere" / "t.txt"
    assert derived({"CHIMERICMESH_TOKEN_FILE": str(f), "HOME": str(account), "USERPROFILE": str(account)}) == Path(os.path.abspath(f))
def test_both_set_token_file_wins(tmp_path):
    f = tmp_path / "tok" / "x"
    assert derived({"CHIMERICMESH_HOME": str(tmp_path / "h"), "CHIMERICMESH_TOKEN_FILE": str(f)}) == Path(os.path.abspath(f))
def test_neither_set_uses_dot_chimericmesh_in_the_account_home(account):
    env = {"HOME": str(account), "USERPROFILE": str(account)}
    assert derived(env) == Path(os.path.abspath(account)) / ".chimericmesh" / "admin.token"
def test_a_tilde_in_the_token_file_is_expanded_for_the_hub_account(account):
    env = {"CHIMERICMESH_TOKEN_FILE": "~/mine/t", "HOME": str(account), "USERPROFILE": str(account)}
    assert derived(env) == Path(os.path.abspath(account)) / "mine" / "t"
def ui_config(app):
    async def go():
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 4000))
        async with httpx.AsyncClient(transport=transport, base_url=BASE) as c:
            return (await c.get("/api/ui-config")).json()
    return asyncio.run(go())
def served(tmp_path, monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    store = Store.open(tmp_path / "u.db", registry=build_registry())
    app = create_app(Hub(store=store), store=store, start_listeners=False, enforce_access=True)
    try:
        return ui_config(app), app.state.access.token_path
    finally:
        store.close()
def test_ui_config_token_file_is_the_derived_absolute_path_home_only(account, tmp_path, monkeypatch):
    home = tmp_path / "hubhome"
    cfg, path = served(tmp_path, monkeypatch, CHIMERICMESH_HOME=home)
    assert cfg["token_file"] == str(Path(os.path.abspath(home)) / "admin.token") == str(path)
    assert os.path.isabs(cfg["token_file"])
def test_ui_config_token_file_only(account, tmp_path, monkeypatch):
    f = tmp_path / "t" / "tok"
    cfg, path = served(tmp_path, monkeypatch, CHIMERICMESH_TOKEN_FILE=f)
    assert cfg["token_file"] == str(Path(os.path.abspath(f))) == str(path)
def test_ui_config_both_set(account, tmp_path, monkeypatch):
    f = tmp_path / "t2" / "tok"
    cfg, _ = served(tmp_path, monkeypatch, CHIMERICMESH_HOME=tmp_path / "hh", CHIMERICMESH_TOKEN_FILE=f)
    assert cfg["token_file"] == str(Path(os.path.abspath(f)))
def test_ui_config_neither_set_uses_the_account_home(account, tmp_path, monkeypatch):
    cfg, _ = served(tmp_path, monkeypatch)
    assert cfg["token_file"] == str(Path(os.path.abspath(account)) / ".chimericmesh" / "admin.token")
def test_enforcement_off_has_no_token_file():
    app = create_app(Hub(), start_listeners=False)
    assert ui_config(app)["token_file"] is None
    app.state.store.close()

def test_readme_states_the_rule_without_a_user_path():
    text = (Path(__file__).resolve().parents[2] / "README.md").read_text(encoding="utf-8")
    section = text[text.index("## Access control"):text.index("## License")]
    assert "account that runs the hub" in section and "CHIMERICMESH_HOME" in section and "CHIMERICMESH_TOKEN_FILE" in section
    assert "not the browser" in section
    assert "C:\\Users" not in section and "/home/" not in section
