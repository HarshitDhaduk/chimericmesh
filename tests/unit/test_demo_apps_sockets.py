"""Sample apps against real loopback sockets: they send, strip CR/LF/NUL, and stop on stdin end-of-file
(demo-mode task 11, R5.1 to R5.3). Fakes bind port 0 on 127.0.0.1; nothing here touches a real hub port."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from chimericmesh.demo import scenario as sc
from chimericmesh.demo.apps import mail_bridge, orders_api, spooler
from chimericmesh.demo.apps.__main__ import parse_args
from chimericmesh.parsers.irc import irc_to_event
from chimericmesh.parsers.syslog import parse_syslog
from chimericmesh.parsers.telnet import telnet_to_event

SRC = Path(__file__).resolve().parents[2] / "src"
EVIL_HOST = "ev\r\nil\x00-1"
RATE = 5.0


class FakeTcp:
    """Accepts connections one after another and records every byte; ``reply`` is sent on connect."""

    def __init__(self, reply: bytes = b"") -> None:
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(4)
        self.srv.settimeout(0.2)
        self.port = self.srv.getsockname()[1]
        self.reply = reply
        self.data = bytearray()
        self.conns: list[socket.socket] = []
        self.done = threading.Event()
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self) -> None:
        while not self.done.is_set():
            try:
                conn, _ = self.srv.accept()
            except OSError:
                continue
            conn.settimeout(0.1)
            self.conns.append(conn)
            if self.reply:
                conn.sendall(self.reply)
            while not self.done.is_set():
                try:
                    chunk = conn.recv(4096)
                except TimeoutError:
                    continue
                except OSError:
                    break
                if not chunk:
                    break
                self.data += chunk

    def send(self, payload: bytes) -> None:
        self.conns[-1].sendall(payload)

    def close(self) -> None:
        self.done.set()
        self.thread.join(timeout=2)
        for c in self.conns:
            c.close()
        self.srv.close()


def _run(target, port: int, **kw):
    stop = threading.Event()
    thread = threading.Thread(
        target=target.run, args=(port,),
        kwargs={"rate": RATE, "stop": stop, "start_tick": sc.QUIET_TICKS, **kw}, daemon=True)
    thread.start()
    return stop, thread


def _finish(stop: threading.Event, thread: threading.Thread) -> None:
    stop.set()
    thread.join(timeout=3)
    assert not thread.is_alive()


def test_orders_api_sends_rfc3164_datagrams_to_the_given_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    sock.settimeout(0.3)
    stop, thread = _run(orders_api, sock.getsockname()[1], host=EVIL_HOST)
    got: list[bytes] = []
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        try:
            got.append(sock.recvfrom(4096)[0])
        except TimeoutError:
            pass
    _finish(stop, thread)
    sock.close()
    assert len(got) >= 4
    for raw in got:
        assert b"\r" not in raw and b"\n" not in raw and b"\x00" not in raw and len(raw) <= sc.SYSLOG_MAX
        ev = parse_syslog(raw.decode())
        assert ev.app == "orders-api" and ev.host == "evil-1" and ev.source == "syslog"
    assert any(parse_syslog(r.decode()).severity == 3 for r in got)


def test_spooler_sends_clean_lines_over_tcp_and_survives_server_replies():
    fake = FakeTcp(reply=b"ChimericMesh telnet intake.\r\n")
    stop, thread = _run(spooler, fake.port, host=EVIL_HOST)
    time.sleep(1.6)
    fake.send(b"ack\r\n")
    _finish(stop, thread)
    data = bytes(fake.data)
    fake.close()
    lines = [x for x in data.split(b"\r\n") if x]
    assert len(lines) >= 4 and b"\x00" not in data and data.count(b"\n") == len(lines)
    ev = telnet_to_event(lines[0] + b"\r\n")
    assert ev is not None and ev.host == "evil-1" and "no space left" in ev.message


def test_mail_bridge_registers_joins_and_sends_privmsg_and_answers_ping():
    fake = FakeTcp(reply=b":chimeric.mesh 001 mail-bridge :Welcome\r\n")
    stop, thread = _run(mail_bridge, fake.port, host=EVIL_HOST)
    time.sleep(0.5)
    fake.send(b"PING :abc\r\n")
    time.sleep(1.5)
    _finish(stop, thread)
    data = bytes(fake.data)
    fake.close()
    lines = data.decode().split("\r\n")
    assert lines[0] == "NICK mail-bridge" and lines[1].startswith("USER mail-bridge ") and lines[2] == "JOIN #ops"
    assert "PONG :abc" in lines
    msgs = [x for x in lines if x.startswith("PRIVMSG #ops :")]
    assert len(msgs) >= 3 and all(len(x.encode()) <= sc.IRC_MAX for x in msgs)
    assert b"\x00" not in data and data.count(b"\n") == len([x for x in lines if x])
    ev = irc_to_event(":mail-bridge!u@h " + msgs[0])
    assert ev is not None and ev.host == "evil-1" and "connection refused" in ev.message


def test_a_tcp_app_reconnects_when_the_server_appears_later():
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()                                       # nothing listens yet
    stop, thread = _run(spooler, port)
    time.sleep(0.6)
    srv = socket.socket()
    srv.bind(("127.0.0.1", port))
    srv.listen(4)
    srv.settimeout(1)
    # A connect that was already in flight when the listener appeared can time out on the client side just as
    # the handshake completes (Windows retries a refused SYN). That connection is accepted and then ends with
    # no data, and the app connects again. So wait, up to a deadline, for any accepted connection to carry a line.
    got = b""
    deadline = time.monotonic() + 15
    while not got and time.monotonic() < deadline:
        try:
            conn, _ = srv.accept()
        except socket.timeout:
            continue
        conn.settimeout(2)
        try:
            got = conn.recv(100)
        except socket.timeout:
            pass
        finally:
            conn.close()
    assert got                                           # a line arrives after the late start
    srv.close()
    _finish(stop, thread)


def test_rate_above_the_cap_is_refused():
    stop = threading.Event()
    with pytest.raises(ValueError):
        orders_api.run(1, rate=sc.MAX_LINES_PER_SECOND + 1, stop=stop)


def test_cli_requires_the_matching_port_and_has_no_defaults():
    with pytest.raises(SystemExit):
        parse_args(["orders-api"])
    with pytest.raises(SystemExit):
        parse_args(["orders-api", "--telnet-port", "9"])
    with pytest.raises(SystemExit):
        parse_args(["orders-api", "--syslog-port", "0"])
    with pytest.raises(SystemExit):
        parse_args(["proxy-worker", "--syslog-port", "9"])
    with pytest.raises(SystemExit):
        parse_args(["orders-api", "--syslog-port", "9", "--rate", "6"])
    ns = parse_args(["mail-bridge", "--irc-port", "16667"])
    assert (ns.app_id, ns.port) == ("mail-bridge", 16667)
    assert parse_args(["spooler", "--telnet-port", "12323"]).port == 12323


def _start(app_id: str, flag: str, port: int) -> subprocess.Popen:
    env = dict(os.environ, PYTHONPATH=str(SRC))
    return subprocess.Popen(
        [sys.executable, "-m", "chimericmesh.demo.apps", app_id, flag, str(port), "--rate", "5"],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)


CASES = [("orders-api", "--syslog-port"), ("spooler", "--telnet-port"), ("mail-bridge", "--irc-port")]


@pytest.mark.parametrize("app_id,flag", CASES)
def test_each_app_exits_on_stdin_end_of_file(app_id, flag):
    fake = FakeTcp()
    proc = _start(app_id, flag, fake.port)
    try:
        time.sleep(1.0)
        assert proc.poll() is None                      # runs while its standard input stays open
        proc.stdin.close()
        assert proc.wait(timeout=6) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
        fake.close()


@pytest.mark.skipif(os.name == "nt", reason="a Windows terminate cannot be caught; stdin end-of-file is the clean path")
def test_posix_terminate_exits_cleanly():
    fake = FakeTcp()
    proc = _start("spooler", "--telnet-port", fake.port)
    try:
        time.sleep(0.8)
        proc.terminate()
        assert proc.wait(timeout=6) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
        fake.close()


def test_terminate_ends_the_process_on_any_platform():
    fake = FakeTcp()
    proc = _start("spooler", "--telnet-port", fake.port)
    try:
        time.sleep(0.8)
        proc.terminate()
        proc.wait(timeout=6)
        assert proc.poll() is not None
    finally:
        if proc.poll() is None:
            proc.kill()
        fake.close()


def test_closed_stdin_at_start_means_exit_not_run_forever():
    fake = FakeTcp()
    env = dict(os.environ, PYTHONPATH=str(SRC))
    proc = subprocess.Popen(
        [sys.executable, "-m", "chimericmesh.demo.apps", "spooler", "--telnet-port", str(fake.port)],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
    try:
        assert proc.wait(timeout=6) == 0
    finally:
        if proc.poll() is None:
            proc.kill()
        fake.close()
