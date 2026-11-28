"""F3 visible signals on the page: the hub version in the footer and a plain hint on a service that never matched."""
from __future__ import annotations
import re
import dashboard_static as ds
from test_dashboard_ux import code, run_pure
def test_hint_is_empty_for_a_service_that_has_seen_events():
    assert run_pure("serviceMatchHint({state:'active',hosts:[],app_names:[],log_sources:[]})") == ""
    assert run_pure("serviceMatchHint({state:'idle',hosts:['h'],app_names:[],log_sources:[]})") == ""
def test_hint_for_a_service_with_nothing_to_match_names_the_missing_fields():
    t = run_pure("serviceMatchHint({state:'never_seen',hosts:[],app_names:[],log_sources:[]})")
    assert "app name" in t and "host" in t and "log file" in t and "Unassigned" not in t
def test_hint_for_a_service_that_has_match_keys_but_no_event_yet():
    t = run_pure("serviceMatchHint({state:'never_seen',hosts:[],app_names:['proxy-worker'],log_sources:[]})")
    assert "No event has matched yet" in t and "Unassigned" in t
    assert run_pure("serviceMatchHint({state:'never_seen',hosts:[],app_names:[],log_sources:[{id:'a'}]})").startswith("No event has matched yet")
def test_hint_survives_missing_fields():
    assert run_pure("serviceMatchHint(null)") == ""
    assert run_pure("serviceMatchHint({state:'never_seen'})").startswith("No app name")
def test_hint_and_version_are_wired_with_text_content_only():
    page = ds.load_page()
    assert re.search(r'<p id="svcHint" class="meta"[^>]*>', page)
    assert re.search(r'<footer[^>]*id="hubVersion"', page)
    assert "serviceMatchHint(" in code("renderServiceHeader") and "$('svcHint')" in code("renderServiceHeader")
    assert "versionText(" in code("loadUiConfig") and "$('hubVersion').textContent" in code("loadUiConfig")
def test_version_text_is_plain_and_safe():
    assert run_pure("[versionText({version:'0.1.0'}), versionText({}), versionText(null), versionText({version:7})]") == [
        "ChimericMesh 0.1.0", "", "", ""]
