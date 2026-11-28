"""Shared builders for the mute tests (demo-mode tasks 8 and 9)."""
from __future__ import annotations

import asyncio

import httpx

from chimericmesh.api import build_registry, create_app
from chimericmesh.parsers import parse_syslog
from chimericmesh.services.models import ServiceFields
from chimericmesh.store import Store

LINE = "<27>Nov 13 11:10:08 db01 {app}[41]: FATAL: could not write block {n}: No space left on device"


def event(app: str = "pg", n: int = 1, host: str = "db01"):
    ev = parse_syslog(LINE.format(app=app, n=n), default_host=host)
    assert ev is not None
    return ev


def make_app(tmp_path=None, *, enforce: bool = False):
    """An app on its own store (file when tmp_path is given), no listeners."""
    path = ":memory:" if tmp_path is None else str(tmp_path / "mute.db")
    store = Store.open(path, registry=build_registry())
    app = create_app(store=store, start_listeners=False, enforce_access=enforce)
    return app, store


def add_service(app, sid: str = "pg", app_names=("pg",)) -> None:
    asyncio.run(app.state.services.create_service(
        ServiceFields(id=sid, name=sid, app_names=tuple(app_names)), actor="t"))


def call(app, method: str, url: str, *, token: str | None = None, **kw):
    headers = dict(kw.pop("headers", {}))
    if token is not None:
        headers["X-Admin-Token"] = token

    async def run():
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1))
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as c:
            return await c.request(method, url, headers=headers, **kw)
    return asyncio.run(run())
