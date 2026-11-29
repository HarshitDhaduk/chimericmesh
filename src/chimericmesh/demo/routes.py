"""Demo routes (demo-mode R4.6, R4.7, R4.10). The only demo file that imports the web stack.
Real hub: ``POST /api/demo/start``, ``POST /api/demo/stop``, ``GET /api/demo/status``.
Demo hub: ``GET /api/demo/status`` and ``POST /api/demo/exit``.
State-changing routes need the header ``X-Chimericmesh-Intent: demo`` (a cross-site page cannot send it without a
pre-flight, and the hub sends no CORS headers), a loopback client address and a default-allowed Host header.
They need no admin token: the first-run user has none, and the action only runs bundled code on loopback.
The supervisor and the config are read from ``app.state`` at request time, so a test can replace them."""
from __future__ import annotations
import os
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from ..services.access import DEFAULT_ALLOWED_HOSTS, host_allowed, is_loopback
from .config import DemoConfig, validate_return_url
from .ports import NoFreePorts
from .supervisor import DemoFailed, DemoStatus, TooSoon
INTENT_HEADER = "X-Chimericmesh-Intent"
INTENT_VALUE = "demo"
DEFAULT_HTTP_PORT = 8000
def own_return_url(environ: "os._Environ[str] | dict[str, str] | None" = None) -> str:
    """Where the demo's "Exit demo" returns: this hub's own configured port, never a value from a request."""
    env = os.environ if environ is None else environ
    try:
        port = int(env.get("CHIMERICMESH_HTTP_PORT", DEFAULT_HTTP_PORT))
    except ValueError:
        port = DEFAULT_HTTP_PORT
    return validate_return_url(f"http://127.0.0.1:{port}/#/home") if 1 <= port <= 65535 else "/"
def status_body(status: DemoStatus) -> dict[str, object]:
    return {"state": status.state, "http_port": status.http_port, "url": status.url, "pid": status.pid,
            "error": status.error}
def _refusal(request: Request) -> JSONResponse | None:
    """None when the request may change the demo; else the 400 or 403 answer."""
    if request.headers.get(INTENT_HEADER) != INTENT_VALUE:
        return JSONResponse({"detail": f"missing {INTENT_HEADER}: {INTENT_VALUE} header"}, status_code=400)
    client = request.client.host if request.client is not None else ""
    if not client or not is_loopback(client) or not host_allowed(request.headers.get("host"), DEFAULT_ALLOWED_HOSTS):
        return JSONResponse({"detail": "the demo can only be controlled from this computer"}, status_code=403)
    return None
def build_real_router() -> APIRouter:
    router = APIRouter()
    @router.get("/api/demo/status")
    async def status(request: Request):
        return status_body(request.app.state.demo_supervisor.status())
    @router.post("/api/demo/start")
    async def start(request: Request):
        refused = _refusal(request)
        if refused is not None:
            return refused
        try:
            result = await request.app.state.demo_supervisor.start(own_return_url())
        except TooSoon as exc:
            body = {"detail": "the demo was stopped a moment ago", "retry_after": round(exc.retry_after, 2)}
            return JSONResponse(body, status_code=429, headers={"Retry-After": str(max(1, int(exc.retry_after + 0.999)))})
        except NoFreePorts:
            return JSONResponse({"detail": "no free ports"}, status_code=503)
        except DemoFailed as exc:
            return JSONResponse({"detail": "the demo could not start", "reason": str(exc)}, status_code=503)
        return status_body(result)
    @router.post("/api/demo/stop")
    async def stop(request: Request):
        refused = _refusal(request)
        if refused is not None:
            return refused
        return status_body(await request.app.state.demo_supervisor.stop())
    return router
def build_demo_router(cfg: DemoConfig) -> APIRouter:
    router = APIRouter()
    def current() -> dict[str, object]:
        return status_body(DemoStatus("running", cfg.ports.http, f"http://127.0.0.1:{cfg.ports.http}/", os.getpid()))
    @router.get("/api/demo/status")
    async def status():
        return current()
    @router.post("/api/demo/exit")
    async def leave(request: Request):
        refused = _refusal(request)
        if refused is not None:
            return refused
        hook = cfg.exit_hook
        if hook is not None:
            hook()                       # asks the server to stop; uvicorn finishes this response first
        return {"ok": True, "return_url": validate_return_url(cfg.return_url)}
    return router
