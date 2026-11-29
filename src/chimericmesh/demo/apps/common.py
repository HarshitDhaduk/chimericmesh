"""Shared plumbing of the sample apps: the only file that opens a socket (R5.2).

Everything talks to ``127.0.0.1`` and a port the caller passes in; there is no default port and no other host."""
from __future__ import annotations

import select
import signal
import socket
import sys
import threading
import time
from collections.abc import Callable, Sequence
from typing import BinaryIO

from chimericmesh.demo.scenario import MAX_LINES_PER_SECOND, clean_host, clean_line

__all__ = ["LOOPBACK", "TcpClient", "UdpSender", "check_rate", "clean_line", "install_stop_signals",
           "local_host", "tick_loop", "watch_stdin"]

LOOPBACK = "127.0.0.1"
CONNECT_TIMEOUT = 1.0


def local_host() -> str:
    """The real computer name (U5), cleaned like ``examples/legacy_app/syslog_log.clean_host``."""
    try:
        return clean_host(socket.gethostname())
    except OSError:
        return "localhost"


def check_rate(rate: float) -> float:
    if not 0 < rate <= MAX_LINES_PER_SECOND:
        raise ValueError(f"rate must be above 0 and at most {MAX_LINES_PER_SECOND} lines per second")
    return float(rate)


def install_stop_signals(stop: threading.Event) -> None:
    """SIGTERM (and SIGBREAK on Windows) end the loop at the next tick instead of killing the process."""
    def handler(signum, frame) -> None:  # noqa: ARG001
        stop.set()
    for name in ("SIGTERM", "SIGBREAK"):
        number = getattr(signal, name, None)
        if number is not None:
            try:
                signal.signal(number, handler)
            except (ValueError, OSError):
                pass                                    # not the main thread, or not supported here


def watch_stdin(on_eof: Callable[[], None], stream: BinaryIO | None = None) -> threading.Thread:
    """A daemon thread that reads standard input until it ends, then calls ``on_eof`` once.
    No standard input at all counts as an end: nothing could ever stop the app otherwise."""
    if stream is None:
        stream = getattr(sys.stdin, "buffer", None)

    def watch() -> None:
        try:
            while stream is not None and stream.read(1024):
                pass
        except (OSError, ValueError):
            pass
        on_eof()

    thread = threading.Thread(target=watch, name="demo-app-stdin", daemon=True)
    thread.start()
    return thread


def tick_loop(rate: float, stop: threading.Event, on_tick: Callable[[int], None], start_tick: int = 0) -> int:
    """Call ``on_tick(n)`` ``rate`` times a second until ``stop`` is set. A slow tick is not made up for,
    so the rate cap holds. Returns the next tick number."""
    period = 1.0 / check_rate(rate)
    tick = max(0, start_tick)
    due = time.monotonic()
    while not stop.is_set():
        on_tick(tick)
        tick += 1
        due += period
        delay = due - time.monotonic()
        if delay < 0:
            due, delay = time.monotonic(), 0.0
        stop.wait(delay)
    return tick


class UdpSender:
    """Fire and forget datagrams to loopback. A refused or failed send is dropped, like real Syslog."""

    def __init__(self, port: int) -> None:
        self._addr = (LOOPBACK, port)
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, data: bytes) -> bool:
        try:
            self._sock.sendto(data, self._addr)
            return True
        except OSError:
            return False

    def close(self) -> None:
        self._sock.close()


class TcpClient:
    """A loopback TCP client that connects on demand and again after any failure.
    ``hello`` lines are sent first on every new connection (IRC registration)."""

    def __init__(self, port: int, hello: Sequence[bytes] = ()) -> None:
        self._addr = (LOOPBACK, port)
        self._hello = tuple(hello)
        self._sock: socket.socket | None = None

    def _connect(self) -> socket.socket | None:
        if self._sock is not None:
            return self._sock
        try:
            sock = socket.create_connection(self._addr, timeout=CONNECT_TIMEOUT)
            for line in self._hello:
                sock.sendall(line)
        except OSError:
            return None
        self._sock = sock
        return sock

    def _drop(self) -> None:
        sock, self._sock = self._sock, None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    def send(self, data: bytes) -> bool:
        sock = self._connect()
        if sock is None:
            return False
        try:
            sock.sendall(data)
            return True
        except OSError:
            self._drop()
            return False

    def poll(self) -> bytes:
        """Whatever the server sent since the last call, without waiting. An end of stream drops the connection."""
        sock = self._sock
        if sock is None:
            return b""
        try:
            ready, _, _ = select.select([sock], [], [], 0)
            if not ready:
                return b""
            chunk = sock.recv(4096)
        except OSError:
            self._drop()
            return b""
        if not chunk:
            self._drop()
        return chunk

    def close(self) -> None:
        self._drop()
