"""Property 3 of demo-mode: sample lines are safe (task 11, R5.3)."""
from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from chimericmesh.demo import scenario as sc

APPS = st.sampled_from(sc.SAMPLE_APP_IDS)
TICKS = st.integers(min_value=0, max_value=10**7)
HOSTS = st.text(max_size=300)
BAD = ("\r", "\n", "\x00")


def _safe(text: str) -> bool:
    return not any(c in text for c in BAD)


@settings(max_examples=200, deadline=None)
@given(APPS, TICKS, HOSTS)
def test_property_3_sample_lines_are_safe(app_id, tick, host):
    severity, text = sc.lines(app_id, tick, host)
    assert 0 <= severity <= 7 and _safe(text)
    syslog = sc.format_syslog(sc.clean_host(host), app_id, 1234, severity, text, "Nov  1 00:00:00")
    assert len(syslog) <= sc.SYSLOG_MAX and _safe(syslog)
    irc = sc.format_irc(text)
    assert len(irc.encode("utf-8")) <= sc.IRC_MAX and _safe(irc) and irc.startswith("PRIVMSG #ops :")
    telnet = sc.format_telnet(text)
    assert telnet.endswith(b"\r\n") and b"\n" not in telnet[:-2] and b"\r" not in telnet[:-2] and b"\x00" not in telnet


@settings(max_examples=100, deadline=None)
@given(APPS, TICKS, HOSTS)
def test_lines_are_a_pure_function(app_id, tick, host):
    assert sc.lines(app_id, tick, host) == sc.lines(app_id, tick, host)


@settings(max_examples=100, deadline=None)
@given(st.text(max_size=2000), st.integers(min_value=0, max_value=1200))
def test_clean_line_never_leaks_control_bytes(text, limit):
    out = sc.clean_line(text, limit)
    assert _safe(out) and len(out) <= limit
