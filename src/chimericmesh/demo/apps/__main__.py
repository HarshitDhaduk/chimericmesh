"""``python -m chimericmesh.demo.apps <app_id> --syslog-port N | --telnet-port N | --irc-port N``.

There is no default port: the caller names the loopback port the app talks to. The app runs until its standard
input ends (the parent that started it is gone or closed the pipe), or until it gets SIGTERM / Ctrl+C."""
from __future__ import annotations

import argparse
import sys
import threading
from collections.abc import Callable, Sequence

from chimericmesh.demo.apps import common, mail_bridge, orders_api, spooler
from chimericmesh.demo.scenario import DEFAULT_RATE, MAX_LINES_PER_SECOND, SAMPLE_APP_IDS

RUNNERS: dict[str, tuple[str, Callable[..., None]]] = {
    "orders-api": ("--syslog-port", orders_api.run),
    "spooler": ("--telnet-port", spooler.run),
    "mail-bridge": ("--irc-port", mail_bridge.run),
}


def _port(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a port number") from None
    if not 1 <= value <= 65535:
        raise argparse.ArgumentTypeError("must be from 1 to 65535")
    return value


def _rate(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a number") from None
    if not 0 < value <= MAX_LINES_PER_SECOND:
        raise argparse.ArgumentTypeError(f"must be above 0 and at most {MAX_LINES_PER_SECOND}")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m chimericmesh.demo.apps",
                                     description="A sample legacy app that talks to a hub on this computer.")
    parser.add_argument("app_id", choices=SAMPLE_APP_IDS)
    parser.add_argument("--syslog-port", type=_port, help="UDP port of the Syslog listener (orders-api)")
    parser.add_argument("--telnet-port", type=_port, help="TCP port of the Telnet intake (spooler)")
    parser.add_argument("--irc-port", type=_port, help="TCP port of the IRC server (mail-bridge)")
    parser.add_argument("--rate", type=_rate, default=DEFAULT_RATE,
                        help=f"lines per second, at most {MAX_LINES_PER_SECOND} (default {DEFAULT_RATE:g})")
    return parser


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Exactly the port flag of the chosen app is required; the others are refused."""
    parser = build_parser()
    ns = parser.parse_args(argv)
    wanted, _ = RUNNERS[ns.app_id]
    given = {flag: getattr(ns, flag[2:].replace("-", "_")) for flag in ("--syslog-port", "--telnet-port", "--irc-port")}
    if given[wanted] is None:
        parser.error(f"{ns.app_id} needs {wanted}")
    extra = [flag for flag, value in given.items() if value is not None and flag != wanted]
    if extra:
        parser.error(f"{ns.app_id} does not take {extra[0]}")
    ns.port = given[wanted]
    return ns


def main(argv: Sequence[str] | None = None) -> int:
    ns = parse_args(argv)
    stop = threading.Event()
    common.install_stop_signals(stop)
    common.watch_stdin(stop.set)
    _, run = RUNNERS[ns.app_id]
    try:
        run(ns.port, rate=ns.rate, stop=stop)
    except KeyboardInterrupt:
        stop.set()
    return 0


if __name__ == "__main__":
    sys.exit(main())
