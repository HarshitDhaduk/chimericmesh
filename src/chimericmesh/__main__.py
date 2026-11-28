"""The `chimericmesh` command (also ``python -m chimericmesh``): start the hub, rotate the token, run the MCP server."""
import importlib
import logging
import os
import sys
from pathlib import Path
import uvicorn
from . import __version__, fsperms
from .api import create_app
from .services import AccessConfigError
from .services.token import TokenStore, resolve_token_path
from .store import StoreCorruptError, StoreOpenError
from .store.config import describe_startup, resolve_home
USAGE = """usage: chimericmesh [start | token --rotate | mcp | demo | --version | --help]

  start            start the hub (the default; ports and bind come from CHIMERICMESH_* environment variables)
  token --rotate   write a new admin token file and print its path
  mcp              run the MCP server on stdio, for Kiro (set CHIMERICMESH_URL if the hub is not on port 8000)
  demo             run the guided demo on its own, without touching your hub
  --version        print the version
  --help           print this text

`python -m chimericmesh` takes the same arguments."""
NO_DEMO = "demo is not installed in this build"
GRACEFUL_SHUTDOWN_SECONDS = 3     # uvicorn cancels a request that is still held after this long (R1-M2)
class MeshServer(uvicorn.Server):
    """A server whose exit request first wakes every held `wait_for_work` call.
    Uvicorn waits for in-flight requests before it runs the lifespan teardown, so a held long poll would keep
    the hub open for up to its full wait. `aclose` makes each waiter return `timeout` at once.
    """
    def handle_exit(self, sig: int, frame) -> None:
        agent = getattr(self.config.app.state, "agent", None)
        if agent is not None:
            agent.aclose()
        super().handle_exit(sig, frame)
def build_server(app, host: str, port: int) -> uvicorn.Server:
    """The server `main` runs. A helper so a test can inspect the configuration."""
    config = uvicorn.Config(app, host=host, port=port, log_level="info",
                            timeout_graceful_shutdown=GRACEFUL_SHUTDOWN_SECONDS)
    return MeshServer(config)
def rotate_token() -> int:
    """Replace the token file and print its path, never the token. A running hub keeps its old token until restart."""
    path = resolve_token_path(os.environ, Path(resolve_home()))
    try:
        if not path.parent.is_dir():
            os.makedirs(path.parent, exist_ok=True)
            fsperms.secure_dir(path.parent)
        # The old content is not read: replacing an invalid file is exactly what --rotate is for.
        TokenStore(path, "").rotate()
    except OSError as exc:
        print(f"token: could not replace {path}: {type(exc).__name__}", file=sys.stderr)
        return 1
    print(path)
    return 0
def start() -> None:
    """Start the hub and block until it stops."""
    try:
        app = create_app()
    except StoreCorruptError as exc:
        print(f"store: {exc.path} is not a valid SQLite database; it was left untouched", file=sys.stderr)
        sys.exit(2)
    except StoreOpenError as exc:
        print(f"store: {exc}", file=sys.stderr)
        sys.exit(2)
    except AccessConfigError as exc:
        print(f"access: {exc}", file=sys.stderr)
        sys.exit(2)
    bind = os.environ.get("CHIMERICMESH_BIND", "127.0.0.1")
    port = int(os.environ.get("CHIMERICMESH_HTTP_PORT", 8000))
    logging.getLogger("chimericmesh").warning(describe_startup(app.state.store.path))
    print(f"ChimericMesh is running at http://{bind}:{port}  (Home page: Try the demo)", flush=True)
    token_path = app.state.access.token_path
    if token_path is not None:
        print(f"admin token file: {token_path}", flush=True)
    build_server(app, bind, port).run()
def run_mcp() -> None:
    """The stdio MCP server, as `python -m chimericmesh.mcp_server` runs it."""
    from .mcp_server import mcp
    mcp.run()
def _demo_module():
    """The demo hub module, which a later task adds. Until then the demo commands say so and exit 1."""
    try:
        return importlib.import_module("chimericmesh.demo.hub")
    except ModuleNotFoundError as exc:
        if exc.name not in ("chimericmesh.demo", "chimericmesh.demo.hub"):
            raise
        print(NO_DEMO, file=sys.stderr)
        sys.exit(1)
def run_demo() -> None:
    _demo_module().run_foreground()
def run_demo_hub(args: list[str]) -> None:
    """Internal: the throwaway hub the demo starts. Not listed in --help."""
    _demo_module().run_child(args)
def _usage_error() -> None:
    print(USAGE, file=sys.stderr)
    sys.exit(2)
def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    command, rest = (args[0], args[1:]) if args else ("start", [])
    if command == "demo-hub":
        run_demo_hub(rest)
    elif command in ("--help", "-h") and not rest:
        print(USAGE)
        sys.exit(0)
    elif command == "--version" and not rest:
        print(f"chimericmesh {__version__}")
        sys.exit(0)
    elif command == "token" and rest == ["--rotate"]:
        sys.exit(rotate_token())
    elif rest:
        _usage_error()
    elif command == "start":
        start()
    elif command == "mcp":
        run_mcp()
    elif command == "demo":
        run_demo()
    else:
        _usage_error()
if __name__ == "__main__":
    main()
