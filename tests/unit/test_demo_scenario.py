"""Demo scenario: pure, deterministic by tick, classified by diagnostics, opens incidents (demo-mode task 11, R5.1 to R5.3)."""
from __future__ import annotations

import asyncio
import time

import pytest

from chimericmesh.demo import scenario as sc
from chimericmesh.diagnostics import classify
from chimericmesh.hub import Hub
from chimericmesh.parsers.irc import irc_to_event
from chimericmesh.parsers.syslog import parse_syslog
from chimericmesh.parsers.telnet import telnet_to_event

HOST = "host-1"
EXPECTED_CATEGORY = {"orders-api": "network", "spooler": "disk", "mail-bridge": "network"}
RESERVED_NICKS = {"dashboard", "chimericbot"}


def test_the_three_apps_are_fixed():
    assert sc.SAMPLE_APP_IDS == ("orders-api", "spooler", "mail-bridge")
    assert sc.MAX_LINES_PER_SECOND == 5 and 0 < sc.DEFAULT_RATE <= 5


@pytest.mark.parametrize("app_id", sc.SAMPLE_APP_IDS)
def test_lines_are_deterministic_by_tick(app_id):
    first = [sc.lines(app_id, t, HOST) for t in range(40)]
    assert first == [sc.lines(app_id, t, HOST) for t in range(40)]
    assert all(isinstance(sev, int) and 0 <= sev <= 7 and text for sev, text in first)


@pytest.mark.parametrize("app_id", sc.SAMPLE_APP_IDS)
def test_quiet_start_then_failure(app_id):
    quiet = [sc.lines(app_id, t, HOST) for t in range(sc.QUIET_TICKS)]
    assert all(sev >= 6 for sev, _ in quiet)
    failures = [sc.lines(app_id, t, HOST) for t in range(sc.QUIET_TICKS, sc.QUIET_TICKS + 60)]
    bad = [f for f in failures if f[0] == 3]
    info = [f for f in failures if f[0] == 6]
    assert len(bad) > len(info) > 0                      # mostly failure, with a 1-in-3 info line mixed in
    assert len({text for _, text in bad}) == 1           # one repeating failure pattern


def test_the_failure_texts_are_the_documented_ones():
    assert sc.lines("orders-api", 10, HOST)[1] == "db pool exhausted: timed out waiting for connection to 10.0.4.12:5432"
    assert sc.lines("spooler", 10, HOST)[1] == f"{HOST}: ERROR no space left on device /var/spool/print"
    assert sc.lines("mail-bridge", 10, HOST)[1] == f"{HOST}: ERROR connection refused to smtp relay 10.0.0.25:25"


@pytest.mark.parametrize("app_id", sc.SAMPLE_APP_IDS)
def test_diagnostics_classifies_each_failure(app_id):
    _, text = sc.lines(app_id, sc.QUIET_TICKS, HOST)
    assert classify(text)[0] == EXPECTED_CATEGORY[app_id]


def test_the_scenario_shows_at_least_two_categories():
    assert len(set(EXPECTED_CATEGORY.values())) >= 2


def test_unknown_app_is_refused():
    with pytest.raises(ValueError):
        sc.lines("proxy-worker", 0, HOST)


def test_one_line_per_tick_and_a_default_rate_within_the_cap():
    assert isinstance(sc.lines("spooler", 3, HOST), tuple) and len(sc.lines("spooler", 3, HOST)) == 2
    assert sc.DEFAULT_RATE <= sc.MAX_LINES_PER_SECOND


def test_irc_nick_and_channel():
    for app_id in sc.SAMPLE_APP_IDS:
        assert app_id not in RESERVED_NICKS
    assert sc.irc_register("mail-bridge") == [
        "NICK mail-bridge", "USER mail-bridge 0 * :mail-bridge demo", "JOIN #ops"]


def test_clean_line_strips_cr_lf_nul_and_cuts():
    assert sc.clean_line("a\r\nb\x00c", 100) == "a b c"
    assert sc.clean_line("x" * 50, 10) == "x" * 10
    assert sc.clean_host("evil\r\nho st\x00") == "evilhost"
    assert sc.clean_host("\r\n") == "localhost"


def test_format_syslog_is_rfc3164_and_parses_back():
    line = sc.format_syslog("host-1", "orders-api", 4242, 3, "boom", "Nov 28 12:00:01")
    assert line == "<131>Nov 28 12:00:01 host-1 orders-api[4242]: boom"
    ev = parse_syslog(line)
    assert (ev.host, ev.app, ev.severity, ev.message) == ("host-1", "orders-api", 3, "boom")


def test_format_helpers_cap_length():
    assert len(sc.format_syslog(HOST, "orders-api", 1, 3, "x" * 5000, "Nov  1 00:00:00")) <= sc.SYSLOG_MAX
    assert len(sc.format_irc("é" * 5000).encode()) <= sc.IRC_MAX
    assert sc.format_telnet("a\r\nb").endswith(b"\r\n") and sc.format_telnet("a\r\nb").count(b"\n") == 1


def test_syslog_stamp_has_no_locale_dependence():
    t = time.struct_time((2026, 11, 8, 9, 5, 7, 0, 0, 0))
    assert sc.syslog_stamp(t) == "Nov  8 09:05:07"


def _event_for(app_id: str, tick: int):
    severity, text = sc.lines(app_id, tick, HOST)
    if app_id == "orders-api":
        return parse_syslog(sc.format_syslog(HOST, app_id, 1, severity, text, "Nov 28 12:00:01"))
    if app_id == "spooler":
        return telnet_to_event(sc.format_telnet(text), host="peer")
    return irc_to_event(f":mail-bridge!u@h {sc.format_irc(text)}")


@pytest.mark.parametrize("app_id", sc.SAMPLE_APP_IDS)
def test_each_app_opens_an_incident_through_the_real_parser_and_hub(app_id):
    async def go():
        hub = Hub()
        opened_at = None
        for tick in range(20):
            ev = _event_for(app_id, tick)
            assert ev is not None
            await hub.ingest(ev)
            if opened_at is None and hub.incidents(status="open"):
                opened_at = tick
        return hub, opened_at

    hub, opened_at = asyncio.run(go())
    incidents = hub.incidents(status="open")
    assert len(incidents) == 1
    assert incidents[0].category == EXPECTED_CATEGORY[app_id]
    # one tick per second at the default rate: the incident opens well inside 20 seconds
    assert opened_at is not None and opened_at / sc.DEFAULT_RATE < 20


def test_telnet_host_without_digit_still_opens_an_incident():
    async def go():
        hub = Hub()
        for tick in range(20):
            _, text = sc.lines("spooler", tick, "printbox")
            ev = telnet_to_event(sc.format_telnet(text), host="peer")
            await hub.ingest(ev)
        return hub

    assert len(asyncio.run(go()).incidents(status="open")) == 1
