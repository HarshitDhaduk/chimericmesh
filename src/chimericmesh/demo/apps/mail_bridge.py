"""mail-bridge: a sample mail gateway that reports to the ``#ops`` IRC channel. After a quiet start its SMTP
relay refuses connections (category: network)."""
from __future__ import annotations

import threading

from chimericmesh.demo.apps import common
from chimericmesh.demo.scenario import DEFAULT_RATE, clean_host, format_irc, irc_register, lines

APP_ID = "mail-bridge"
MAX_BUFFER = 8192


def _answers(buffer: bytes) -> tuple[list[bytes], bytes]:
    """PONG lines for the complete PING lines in ``buffer``, and the unfinished rest."""
    *complete, rest = buffer.split(b"\n")
    out: list[bytes] = []
    for raw in complete:
        text = raw.decode("utf-8", "replace").strip("\r")
        if text.upper().startswith("PING"):
            token = common.clean_line(text[4:].lstrip(" :"), 400)
            out.append(f"PONG :{token}\r\n".encode("utf-8", "replace"))
    return out, rest[-MAX_BUFFER:]


def run(port: int, *, rate: float = DEFAULT_RATE, stop: threading.Event, host: str | None = None,
        start_tick: int = 0) -> None:
    """Register as ``mail-bridge``, join ``#ops`` and send one PRIVMSG per tick to ``127.0.0.1:<port>``."""
    common.check_rate(rate)
    name = common.local_host() if host is None else clean_host(host)
    hello = [f"{line}\r\n".encode("utf-8") for line in irc_register(APP_ID)]
    client = common.TcpClient(port, hello=hello)
    pending = b""

    def on_tick(tick: int) -> None:
        nonlocal pending
        _, text = lines(APP_ID, tick, name)
        client.send(f"{format_irc(text)}\r\n".encode("utf-8", "replace"))
        chunk = client.poll()
        if chunk:
            replies, pending = _answers(pending + chunk)
            for reply in replies:
                client.send(reply)

    try:
        common.tick_loop(rate, stop, on_tick, start_tick)
    finally:
        client.close()
