"""Free loopback ports for the demo hub (demo-mode R4.2): five distinct numbers, never the user's hub ports."""
from __future__ import annotations
import socket
from collections.abc import Callable
from dataclasses import dataclass
RESERVED_PORTS = frozenset({8000, 5514, 6667, 2323})   # defaults of the user's own hub
ATTEMPTS = 20
LOOPBACK = "127.0.0.1"
class NoFreePorts(RuntimeError):
    """Twenty tries did not give five usable ports."""
@dataclass(frozen=True)
class DemoPorts:
    http: int
    syslog: int
    syslog_tcp: int
    irc: int
    telnet: int
    def all(self) -> tuple[int, int, int, int, int]:
        return (self.http, self.syslog, self.syslog_tcp, self.irc, self.telnet)
def free_port() -> int:
    """A port the system hands out on 127.0.0.1 that is also free for UDP. Raises ``OSError`` when it is not."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as tcp:
        tcp.bind((LOOPBACK, 0))
        port = int(tcp.getsockname()[1])
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
            udp.bind((LOOPBACK, port))
    return port
def pick_ports(binder: Callable[[], int] = free_port, attempts: int = ATTEMPTS) -> DemoPorts:
    """Five distinct ports from ``binder``. A failure, a reserved number or a repeat uses up one attempt."""
    chosen: list[int] = []
    failures = 0
    while len(chosen) < 5:
        if failures >= attempts:
            raise NoFreePorts(f"no free loopback ports after {attempts} attempts")
        try:
            port = binder()
        except OSError:
            failures += 1
            continue
        if port in RESERVED_PORTS or port in chosen or not 1 <= port <= 65535:
            failures += 1
            continue
        chosen.append(port)
    return DemoPorts(*chosen)
