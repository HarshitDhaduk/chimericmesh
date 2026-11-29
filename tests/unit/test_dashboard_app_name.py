"""The Add service form fills App names from the Name, and every "nothing found" state offers the form."""
from __future__ import annotations
import dashboard_static as ds
from test_dashboard_core import case_names, pure_block
from test_dashboard_ux import code, run_pure


def test_default_app_names_uses_the_name_as_typed_when_it_is_one_word():
    assert run_pure("[defaultAppNames('proxy-worker'), defaultAppNames('  Proxy_Worker.exe  '), defaultAppNames('nginx')]") == [
        "proxy-worker", "Proxy_Worker.exe", "nginx"]


def test_default_app_names_falls_back_to_the_slug_when_the_name_has_other_characters():
    # A syslog app name never contains a space, so the typed name could not match; the slug can.
    assert run_pure("[defaultAppNames('Web Proxy (prod)'), defaultAppNames('Order  API')]") == ["web-proxy-prod", "order-api"]


def test_default_app_names_is_empty_for_nothing_usable():
    assert run_pure("[defaultAppNames(''), defaultAppNames('   '), defaultAppNames(null), defaultAppNames(undefined), defaultAppNames('!!!')]") == ["", "", "", "", ""]
    assert run_pure("defaultAppNames('x'.repeat(300)).length") <= 64
    assert run_pure("defaultAppNames('a,b')") == "a-b"  # a comma would split into two app names


def test_actor_text_client_case_kept_under_the_cap():
    assert run_pure("[actorText('client:127.0.0.1'), actorText('rest:x'), actorText('x')]") == ["browser", "API", "x"]


def test_default_app_names_is_pure_wired_and_has_a_case():
    assert "defaultAppNames" in ds.functions(pure_block())
    assert case_names().count("defaultAppNames") >= 1


def test_form_fills_app_names_from_the_name_in_create_mode_only():
    body = code("renderServiceForm")
    assert "defaultAppNames(" in body and "appsEdited" in body
    assert "if (!appsEdited) appsIn.value = defaultAppNames(nameIn.value)" in body
    assert body.index("appsEdited") > body.index("const appsIn")
    assert body.count("defaultAppNames(") == 1  # not used to build the edit value


def test_form_opens_on_services_and_can_focus_a_field():
    body = code("openServiceForm")
    assert "#/services" in body and "showRoute()" in body and "renderServiceForm(" in body
    assert "function renderServiceForm(s, focusId)" in ds.script_text()


def test_discovery_empty_scan_button_opens_the_form_on_services():
    body = code("renderDiscovery")
    assert "openServiceForm(null)" in body and "renderServiceForm(null)" not in body


def test_never_matched_service_page_has_an_edit_button():
    page = ds.load_page()
    assert 'id="svcHintEdit"' in page
    body = code("renderServiceHeader")
    assert "svcHintEdit" in body and "openServiceForm(" in body and "hintEditField(" in body
    assert "innerHTML" not in body


def test_hint_edit_target_is_the_app_names_field_only_when_it_is_empty():
    assert run_pure("[hintEditField({state:'never_seen',app_names:[]}), hintEditField({state:'never_seen',app_names:['a']}),"
                    " hintEditField({state:'active',app_names:[]}), hintEditField({state:'never_seen',app_names:[],builtin:true}), hintEditField(null)]") == [
        "svcFApps", "svcFName", "", "", ""]


def test_services_list_empty_state_uses_the_same_opener():
    assert "openServiceForm(null)" in code("renderServices")



def test_state_label_stopped_source_case_kept_under_the_cap():
    assert run_pure("stateLabel('source','stopped')") == "stopped"

def test_rel_time_seconds_case_moved_out_of_the_self_test():
    assert run_pure("relTime(9988, 10000)") == "12 s ago"
