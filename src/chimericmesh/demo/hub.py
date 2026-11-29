"""The demo hub process and the foreground command (demo-mode R4.2, R4.8, R4.12).
``run_child`` is what the real hub's supervisor starts (``python -m chimericmesh.demo.hub``, also
``chimericmesh demo-hub``). It refuses to run unless the environment is the one ``demo.env.build_env`` makes, so a
bug cannot point it at a real database. ``run_foreground`` is ``chimericmesh demo``: the same hub in this process,
with a fresh temporary home and the environment replaced by the demo environment.
A running demo touches its home's marker every minute (``demo.watch``), so an abandoned home can be told from a live
one however long the demo has been up.
"""
from __future__ import annotations
import argparse
import os
import signal
import sys
import tempfile
import threading
from collections.abc import Callable, MutableMapping, Mapping, Sequence
from pathlib import Path
from .config import DEMO_MARKER, DemoConfig, validate_return_url
from .env import build_env
from .ports import DemoPorts, NoFreePorts, pick_ports
from .supervisor import cleanup_stale, make_demo_home, remove_home
from .watch import start_heartbeat, watch_stdin as watch_parent_stdin
Serve = Callable[..., int]
LOOPBACK = "127.0.0.1"
class _Parser(argparse.ArgumentParser):
    def error(self, message: str):  # noqa: D401 - argparse hook: never print and exit from inside the parser
        raise ValueError(message)
def parse_child_args(argv: Sequence[str]) -> argparse.Namespace:
    """The fixed argument set of the child. Raises ``ValueError`` for anything else."""
    parser = _Parser(prog="chimericmesh demo-hub", add_help=False, allow_abbrev=False, exit_on_error=False)
    parser.add_argument("--http-port", type=int, required=True)
    parser.add_argument("--return-url", default="/")
    parser.add_argument("--watch-stdin", action="store_true")
    try:
        args = parser.parse_args(list(argv))
    except argparse.ArgumentError as exc:
        raise ValueError(str(exc)) from None
    if not 1 <= args.http_port <= 65535:
        raise ValueError("--http-port must be 1 to 65535")
    return args
def _port(environ: Mapping[str, str], name: str) -> int:
    try:
        value = int(environ[name])
    except (KeyError, ValueError):
        raise ValueError(f"{name} is not a port number") from None
    if not 1 <= value <= 65535:
        raise ValueError(f"{name} is not a port number")
    return value
def ports_from_env(environ: Mapping[str, str]) -> DemoPorts:
    """The five demo ports the supervisor put into the environment. Raises ``ValueError``."""
    return DemoPorts(_port(environ, "CHIMERICMESH_HTTP_PORT"), _port(environ, "CHIMERICMESH_SYSLOG_PORT"),
                     _port(environ, "CHIMERICMESH_SYSLOG_TCP_PORT"), _port(environ, "CHIMERICMESH_IRC_PORT"),
                     _port(environ, "CHIMERICMESH_TELNET_PORT"))
def check_child_environment(environ: Mapping[str, str], http_port: int) -> str | None:
    """None when the environment is a demo environment; else the reason the child must not start."""
    if environ.get("CHIMERICMESH_DEMO") != "1":
        return "CHIMERICMESH_DEMO=1 is required"
    if environ.get("CHIMERICMESH_DB") != ":memory:":
        return "CHIMERICMESH_DB must be :memory: for the demo"
    if environ.get("CHIMERICMESH_BIND") != LOOPBACK:
        return f"CHIMERICMESH_BIND must be {LOOPBACK} for the demo"
    home = environ.get("CHIMERICMESH_HOME")
    if not home:
        return "CHIMERICMESH_HOME (the demo home) is not set"
    if not (Path(home) / DEMO_MARKER).is_file():
        return "the demo home has no demo marker file"
    try:
        ports = ports_from_env(environ)
    except ValueError as exc:
        return str(exc)
    if ports.http != http_port:
        return "--http-port does not match CHIMERICMESH_HTTP_PORT"
    return None
def _serve(cfg: DemoConfig, port: int, *, watch_stdin: bool, home: Path) -> int:
    """Build the demo app and run it until it is asked to stop (button, parent death, signal)."""
    from ..__main__ import build_server
    from ..api import create_app
    app = create_app(enforce_access=False, demo=cfg)
    server = build_server(app, LOOPBACK, port)
    def ask_to_stop() -> None:
        server.should_exit = True
    cfg.exit_hook = ask_to_stop
    stop_beat = threading.Event()
    start_heartbeat(home, stop_beat)
    if watch_stdin:
        watch_parent_stdin(ask_to_stop)
    try:
        server.run()
    finally:
        stop_beat.set()
    return 0
def run_child(argv: Sequence[str], environ: Mapping[str, str] | None = None, *, serve: Serve | None = None) -> int:
    """Run the demo hub for a supervisor. Returns the exit code (2 for a refusal)."""
    env = os.environ if environ is None else environ
    try:
        args = parse_child_args(argv)
    except ValueError as exc:
        print(f"demo-hub: {exc}", file=sys.stderr)
        return 2
    reason = check_child_environment(env, args.http_port)
    if reason is not None:
        print(f"demo-hub: refusing to start: {reason}", file=sys.stderr)
        return 2
    home = Path(env["CHIMERICMESH_HOME"])
    cfg = DemoConfig(return_url=validate_return_url(args.return_url), home=str(home), ports=ports_from_env(env))
    return (serve or _serve)(cfg, args.http_port, watch_stdin=args.watch_stdin, home=home)
def run_foreground(*, serve: Serve | None = None, environ: MutableMapping[str, str] | None = None,
                   temp_root: str | os.PathLike[str] | None = None) -> int:
    """``chimericmesh demo``: one demo hub in this process. Returns the exit code."""
    env = os.environ if environ is None else environ
    root = Path(temp_root) if temp_root is not None else Path(tempfile.gettempdir())
    try:
        ports = pick_ports()
    except NoFreePorts:
        print("demo: no free ports on this computer", file=sys.stderr)
        return 1
    cleanup_stale(root)
    home = make_demo_home(root)
    scrubbed = build_env(env, home, ports)
    env.clear()                         # nothing of the user's settings (database, token, webhook) stays in this process
    env.update(scrubbed)
    cfg = DemoConfig(return_url="/", home=str(home), ports=ports)
    print(f"ChimericMesh demo is running at http://{LOOPBACK}:{ports.http}/  (Ctrl+C to stop)", flush=True)
    code = 0
    saved = _interrupt_on_stop_signals()
    try:
        code = (serve or _serve)(cfg, ports.http, watch_stdin=False, home=home)
    except KeyboardInterrupt:
        code = 0
    except Exception as exc:  # noqa: BLE001 - the one place that turns any failure into a message and an exit code
        print(f"demo: could not run ({type(exc).__name__}: {exc})", file=sys.stderr)
        code = 1
    finally:
        _restore_signals(saved)
        remove_home(home, root)
    return code
def _interrupt(signum, frame) -> None:  # noqa: ARG001
    raise KeyboardInterrupt
def _interrupt_on_stop_signals() -> dict[int, object]:
    """SIGTERM and SIGBREAK (Ctrl+Break, the Ctrl+C of a Windows process group) raise ``KeyboardInterrupt`` like
    SIGINT. Uvicorn shuts down gracefully on them and then raises the signal again; with the default handler that
    would end the process before the demo home is removed."""
    saved: dict[int, object] = {}
    if threading.current_thread() is not threading.main_thread():
        return saved
    for name in ("SIGTERM", "SIGBREAK"):
        number = getattr(signal, name, None)
        if number is not None:
            try:
                saved[number] = signal.signal(number, _interrupt)
            except (OSError, ValueError):
                pass
    return saved
def _restore_signals(saved: dict[int, object]) -> None:
    for number, handler in saved.items():
        try:
            signal.signal(number, handler)
        except (OSError, ValueError, TypeError):
            pass
def exit_now(code: int) -> None:
    """End this process at once, without interpreter finalization. The stdin watcher thread is still blocked in a
    read when the hub is stopped by the Exit button; on Windows finalization then waits on its lock, crashes with a
    fatal error and the process lingers for about 7 seconds (measured), which keeps the real hub reporting the demo.
    Everything this process owns (sample apps, listeners, the database) was closed by the server shutdown."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except (OSError, ValueError, AttributeError):
            pass
    os._exit(code)
if __name__ == "__main__":
    exit_now(run_child(sys.argv[1:]))
