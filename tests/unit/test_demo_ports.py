"""Demo ports (demo-mode task 13.1): five distinct loopback ports, never the user's hub ports."""
from __future__ import annotations
import socket
import pytest
from chimericmesh.demo import ports as ports_mod
from chimericmesh.demo.ports import RESERVED_PORTS, DemoPorts, NoFreePorts, free_port, pick_ports
def test_reserved_ports_are_the_four_default_hub_ports():
    assert RESERVED_PORTS == frozenset({8000, 5514, 6667, 2323})
def test_pick_ports_returns_five_distinct_numbers():
    p = pick_ports()
    numbers = p.all()
    assert len(numbers) == 5 and len(set(numbers)) == 5
    assert all(1024 <= n <= 65535 for n in numbers)
    assert not set(numbers) & RESERVED_PORTS
def test_picked_ports_are_free_on_loopback_for_tcp_and_udp():
    for n in pick_ports().all():
        for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
            with socket.socket(socket.AF_INET, kind) as s:
                s.bind(("127.0.0.1", n))
def test_the_default_binder_only_binds_loopback(monkeypatch):
    seen: list[object] = []
    real = socket.socket.bind
    def spy(self, addr):
        seen.append(addr)
        return real(self, addr)
    monkeypatch.setattr(socket.socket, "bind", spy)
    pick_ports()
    assert seen, "the binder must really bind"
    assert {a[0] for a in seen} == {"127.0.0.1"}
def test_free_port_returns_a_bindable_port():
    n = free_port()
    assert 1024 <= n <= 65535 and n not in RESERVED_PORTS
def test_twenty_failures_raise_no_free_ports():
    calls: list[int] = []
    def binder() -> int:
        calls.append(1)
        raise OSError("busy")
    with pytest.raises(NoFreePorts):
        pick_ports(binder)
    assert len(calls) == 20
def test_a_few_failures_are_retried():
    answers = iter([OSError("x"), 40001, OSError("y"), 40002, 40003, 40004, 40005])
    def binder() -> int:
        a = next(answers)
        if isinstance(a, Exception):
            raise a
        return a
    assert pick_ports(binder).all() == (40001, 40002, 40003, 40004, 40005)
def test_reserved_and_duplicate_answers_count_as_failures():
    answers = iter([8000, 5514, 6667, 2323, 40001, 40001, 40002, 40003, 40004, 40005])
    p = pick_ports(lambda: next(answers))
    assert p.all() == (40001, 40002, 40003, 40004, 40005)
def test_only_reserved_answers_exhaust_the_attempts():
    with pytest.raises(NoFreePorts):
        pick_ports(lambda: 8000)
def test_field_order_is_http_syslog_syslog_tcp_irc_telnet():
    p = DemoPorts(1, 2, 3, 4, 5)
    assert (p.http, p.syslog, p.syslog_tcp, p.irc, p.telnet) == (1, 2, 3, 4, 5)
def test_module_has_no_hard_coded_hub_ports_in_the_bind_path():
    assert "bind(('0.0.0.0'" not in open(ports_mod.__file__, encoding="utf-8").read()
