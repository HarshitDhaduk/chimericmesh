"""The pure scenario of the three sample apps (demo-mode R5.1 to R5.3).

Every function here is total and deterministic: the same app, tick and host give the same line. A sample app
is quiet for ``QUIET_TICKS`` ticks, then repeats one failure pattern, with an info line in every third tick.
Formatting helpers strip CR, LF and NUL and cap length, so no input can smuggle a second protocol line.
Standard library only; nothing here touches a socket, a clock or a file."""
from __future__ import annotations

import random
import re
import time

SAMPLE_APP_IDS = ("orders-api", "spooler", "mail-bridge")
SEED = 1031
QUIET_TICKS = 10
MAX_LINES_PER_SECOND = 5
DEFAULT_RATE = 1.0                  # ticks per second; one line per tick
SYSLOG_MAX = 900                    # characters per datagram
IRC_MAX = 510                       # bytes per line, without the CRLF
TEXT_MAX = 400
TELNET_MAX = 500
CHANNEL = "#ops"
FACILITY_LOCAL0 = 16
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")
_FAILURE = {
    "orders-api": "db pool exhausted: timed out waiting for connection to 10.0.4.12:5432",
    "spooler": "{host}: ERROR no space left on device /var/spool/print",
    "mail-bridge": "{host}: ERROR connection refused to smtp relay 10.0.0.25:25",
}
_INFO = {
    "orders-api": ("order {n} accepted", "GET /orders/{n} 200", "cache warm, {n} keys loaded"),
    "spooler": ("{host}: job {n} sent to printer lp0", "{host}: printer lp0 idle", "{host}: job {n} finished"),
    "mail-bridge": ("{host}: relayed message {n}", "{host}: queue length {n}", "{host}: relay session open"),
}


def clean_line(text: str, limit: int) -> str:
    """Control characters (CR, LF, NUL included) become one space; the result is cut to ``limit`` characters."""
    return _CONTROL.sub(" ", str(text)).strip()[: max(0, limit)]


def clean_host(name: str) -> str:
    """The real computer name, reduced to what a Syslog host field and an IRC prefix can hold (U5)."""
    return re.sub(r"[^A-Za-z0-9._-]", "", str(name))[:63] or "localhost"


def _cut_bytes(text: str, limit: int) -> str:
    return text.encode("utf-8")[: max(0, limit)].decode("utf-8", "ignore")


def lines(app_id: str, tick: int, host: str = "localhost") -> tuple[int, str]:
    """``(severity, text)`` of one tick. Raises ``ValueError`` for an app that is not a sample app."""
    if app_id not in _FAILURE:
        raise ValueError(f"unknown sample app: {app_id!r}")
    safe_host = clean_host(host)
    tick = max(0, int(tick))
    rng = random.Random(f"{SEED}:{app_id}:{tick}")
    if tick >= QUIET_TICKS and (tick - QUIET_TICKS) % 3 != 2:
        text = _FAILURE[app_id].format(host=safe_host)
        return 3, clean_line(text, TEXT_MAX)
    text = rng.choice(_INFO[app_id]).format(host=safe_host, n=rng.randint(1000, 9999))
    return 6, clean_line(text, TEXT_MAX)


def syslog_stamp(moment: time.struct_time) -> str:
    """RFC 3164 timestamp without locale: ``Nov  8 09:05:07``."""
    return (f"{MONTHS[(moment.tm_mon - 1) % 12]} {moment.tm_mday:2d} "
            f"{moment.tm_hour:02d}:{moment.tm_min:02d}:{moment.tm_sec:02d}")


def format_syslog(host: str, app: str, pid: int, severity: int, text: str, stamp: str) -> str:
    """One RFC 3164 datagram of at most ``SYSLOG_MAX`` characters."""
    pri = FACILITY_LOCAL0 * 8 + min(7, max(0, int(severity)))
    head = f"<{pri}>{clean_line(stamp, 15)} {clean_host(host)} {clean_line(app, 40).replace(' ', '')}[{max(0, int(pid))}]: "
    return head + clean_line(text, SYSLOG_MAX - len(head))


def format_irc(text: str, channel: str = CHANNEL) -> str:
    """``PRIVMSG <channel> :<text>`` of at most ``IRC_MAX`` bytes, without the CRLF."""
    chan = re.sub(r"[^#A-Za-z0-9_-]", "", channel)[:30] or CHANNEL
    head = f"PRIVMSG {chan} :"
    body = clean_line(text, IRC_MAX)
    return head + _cut_bytes(body, IRC_MAX - len(head.encode("utf-8"))).rstrip()


def format_telnet(text: str) -> bytes:
    """One line for the Telnet intake, ending in CRLF."""
    return clean_line(text, TELNET_MAX).encode("utf-8", "replace") + b"\r\n"


def irc_register(nick: str, channel: str = CHANNEL) -> list[str]:
    """The registration lines, in order. The nick is a sample app id, never a reserved nick."""
    safe = re.sub(r"[^A-Za-z0-9_-]", "", nick)[:30] or "demo"
    return [f"NICK {safe}", f"USER {safe} 0 * :{safe} demo", f"JOIN {channel}"]
