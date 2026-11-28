"""orders-api: a sample web backend that logs to Syslog over UDP (RFC 3164). After a quiet start its database
pool is exhausted and every request times out (category: network)."""
from __future__ import annotations

import os
import threading
import time

from chimericmesh.demo.apps import common
from chimericmesh.demo.scenario import DEFAULT_RATE, clean_host, format_syslog, lines, syslog_stamp

APP_ID = "orders-api"


def run(port: int, *, rate: float = DEFAULT_RATE, stop: threading.Event, host: str | None = None,
        start_tick: int = 0) -> None:
    """Send one datagram per tick to ``127.0.0.1:<port>`` until ``stop`` is set."""
    common.check_rate(rate)
    name = common.local_host() if host is None else clean_host(host)
    pid = os.getpid()
    sender = common.UdpSender(port)

    def on_tick(tick: int) -> None:
        severity, text = lines(APP_ID, tick, name)
        datagram = format_syslog(name, APP_ID, pid, severity, text, syslog_stamp(time.localtime()))
        sender.send(datagram.encode("utf-8", "replace"))

    try:
        common.tick_loop(rate, stop, on_tick, start_tick)
    finally:
        sender.close()
