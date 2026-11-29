"""REST routes of the mute module. The only file of the module that may import FastAPI.

Mute needs the admin token. Unmute does not: it only brings events back (the same side as pause and
revoke in auto-approval). A store failure is left to the app's ``StoreError`` handler (503).
"""
from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from chimericmesh.services.routes import default_actor

from .models import UnknownKey
from .store import MuteStore


def _answer(mutes: MuteStore, key: str) -> dict:
    muted, dropped = mutes.mutes.view(key)
    return {"service_id": key, "muted": muted, "events_dropped": dropped}


def build_router(mutes: MuteStore, require_admin: Callable,
                 *, audit_actor: Callable[[Request], str] = default_actor) -> APIRouter:
    router = APIRouter()
    not_found = JSONResponse({"detail": "not found"}, status_code=404)

    @router.put("/api/services/{service_id}/mute", dependencies=[Depends(require_admin)])
    async def mute(service_id: str, request: Request):
        try:
            await mutes.mute(service_id, audit_actor(request))
        except UnknownKey:
            return not_found
        return _answer(mutes, service_id)

    @router.delete("/api/services/{service_id}/mute")
    async def unmute(service_id: str, request: Request):
        try:
            await mutes.unmute(service_id, audit_actor(request))
        except UnknownKey:
            return not_found
        return _answer(mutes, service_id)

    @router.get("/api/mutes")
    async def list_mutes():
        return mutes.mutes.snapshot()

    return router
