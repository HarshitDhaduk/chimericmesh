"""spooler: a sample print spooler that sends its log lines to the Telnet intake, one line per tick. After a
quiet start its spool disk is full (category: disk)."""
from __future__ import annotations

import threading

from chimericmesh.demo.apps import common
from chimericmesh.demo.scenario import DEFAULT_RATE, clean_host, format_telnet, lines

APP_ID = "spooler"


def run(port: int, *, rate: float = DEFAULT_RATE, stop: threading.Event, host: str | None = None,
        start_tick: int = 0) -> None:
    """Send one line per tick to ``127.0.0.1:<port>`` until ``stop`` is set; reconnect when the hub restarts."""
    common.check_rate(rate)
    name = common.local_host() if host is None else clean_host(host)
    client = common.TcpClient(port)

    def on_tick(tick: int) -> None:
        _, text = lines(APP_ID, tick, name)
        client.send(format_telnet(text))
        client.poll()                                   # read and drop the banner and the acks

    try:
        common.tick_loop(rate, stop, on_tick, start_tick)
    finally:
        client.close()
