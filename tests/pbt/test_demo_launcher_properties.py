"""Property 6 (demo-mode task 13.2): every argument list the code can build starts with ``sys.executable``,
``-m`` and one of two fixed module names, and no input text reaches it unchecked."""
from __future__ import annotations
import sys
from hypothesis import given, settings, strategies as st
from chimericmesh.demo.config import validate_return_url
from chimericmesh.demo.launcher import APPS_MODULE, HUB_MODULE, check_argv, demo_hub_argv, sample_argv
from chimericmesh.demo.ports import DemoPorts
from chimericmesh.demo.scenario import SAMPLE_APP_IDS
ports = st.integers(min_value=1, max_value=65535)
demo_ports = st.builds(DemoPorts, ports, ports, ports, ports, ports)
app_ids = st.one_of(st.sampled_from(SAMPLE_APP_IDS), st.text(max_size=30), st.none(), st.integers())
@settings(max_examples=300, deadline=None)
@given(demo_ports, st.text(max_size=120))
def test_property_6_hub_argv(p, url):
    argv = demo_hub_argv(p, url)
    assert argv[:2] == [sys.executable, "-m"] and argv[2] == HUB_MODULE
    assert all(isinstance(a, str) for a in argv)
    assert f"--return-url={validate_return_url(url)}" in argv
    assert len([a for a in argv if a.startswith("--return-url")]) == 1
    check_argv(argv)
@settings(max_examples=300, deadline=None)
@given(demo_ports, app_ids)
def test_property_6_sample_argv(p, app_id):
    try:
        argv = sample_argv(app_id, p)
    except ValueError:
        assert app_id not in SAMPLE_APP_IDS
        return
    assert app_id in SAMPLE_APP_IDS
    assert argv[:2] == [sys.executable, "-m"] and argv[2] == APPS_MODULE and argv[3] == app_id
    assert len(argv) == 6 and argv[5].isdigit()
    check_argv(argv)
@settings(max_examples=300, deadline=None)
@given(st.lists(st.text(max_size=20), max_size=7))
def test_property_6_check_argv_rejects_arbitrary_lists(argv):
    try:
        check_argv(argv)
    except ValueError:
        return
    assert argv[:2] == [sys.executable, "-m"] and argv[2] in (HUB_MODULE, APPS_MODULE)
