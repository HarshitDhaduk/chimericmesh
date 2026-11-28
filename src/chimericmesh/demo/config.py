"""Fixed demo values and the return-URL check (demo-mode R4.10). Nothing here reads a request."""
from __future__ import annotations
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit
from .ports import DemoPorts
DEMO_MARKER = ".chimericmesh-demo"        # written into every demo home; deletion needs it
HOME_PREFIX = "chimericmesh-demo-"
FALLBACK_RETURN_URL = "/"
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
RETURN_URL_MAX = 200
def validate_return_url(value: object) -> str:
    """``value`` when it is a plain ``http`` URL to a loopback host, else ``"/"``. Never raises."""
    if not isinstance(value, str) or not value or len(value) > RETURN_URL_MAX:
        return FALLBACK_RETURN_URL
    if any(ord(c) <= 32 or ord(c) == 127 or c == "\\" for c in value):
        return FALLBACK_RETURN_URL
    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError:
        return FALLBACK_RETURN_URL
    if parts.scheme != "http" or "@" in parts.netloc or parts.hostname not in LOOPBACK_HOSTS:
        return FALLBACK_RETURN_URL
    if port is not None and not 1 <= port <= 65535:
        return FALLBACK_RETURN_URL
    return value
@dataclass
class DemoConfig:
    """What ``create_app(demo=...)`` needs to become the demo hub. ``spawner`` is None for the real launcher.
    ``exit_hook`` is set by the process that runs the server; ``POST /api/demo/exit`` calls it."""
    return_url: str
    home: str
    ports: DemoPorts
    spawner: Any = None
    exit_hook: Callable[[], None] | None = None
    agent_poll: float = 1.0
