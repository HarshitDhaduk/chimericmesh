"""Liveness helpers of a demo process (demo-mode R4.8, R4.11).
``start_heartbeat`` keeps the home's marker file fresh while the demo runs. The demo has no time limit, so the
only safe way to tell an abandoned home from a live one is that the live one is touched: ``cleanup_stale``
removes a home only when its marker has not been touched for ``STALE_AFTER`` seconds (far more than the
interval). ``watch_stdin`` calls back at end-of-file of standard input, which is how a child learns that its
parent is gone.
"""
from __future__ import annotations
import os
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO
from .config import DEMO_MARKER
HEARTBEAT_INTERVAL = 60.0       # seconds between touches of the marker
def start_heartbeat(home: str | os.PathLike[str], stop: threading.Event,
                    interval: float = HEARTBEAT_INTERVAL) -> threading.Thread:
    """A daemon thread that touches ``<home>/.chimericmesh-demo`` every ``interval`` seconds until ``stop`` is set.
    A missing marker or a failed touch is ignored; the next beat tries again."""
    marker = Path(home) / DEMO_MARKER
    def beat() -> None:
        while not stop.is_set():
            try:
                os.utime(marker)
            except OSError:
                pass
            stop.wait(max(0.01, interval))
    thread = threading.Thread(target=beat, name="demo-heartbeat", daemon=True)
    thread.start()
    return thread
def watch_stdin(on_eof: Callable[[], None], stream: BinaryIO | None = None) -> threading.Thread:
    """A daemon thread that reads standard input until it ends, then calls ``on_eof`` once.
    No standard input at all counts as an end: nothing could ever stop the child otherwise."""
    if stream is None:
        stream = getattr(sys.stdin, "buffer", None)
    def watch() -> None:
        try:
            while stream is not None and stream.read(1024):
                pass
        except (OSError, ValueError):
            pass
        on_eof()
    thread = threading.Thread(target=watch, name="demo-hub-stdin", daemon=True)
    thread.start()
    return thread
