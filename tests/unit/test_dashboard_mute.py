"""Mute toggle in the dashboard (demo-mode task 10, R3.5, R3.9).

Pure text functions run through node; the DOM builders are checked from their source, like the other
dashboard tests (the page is never executed here; the headless-browser pass is a Manual step).
"""
from __future__ import annotations

import re

import dashboard_static as ds
from test_dashboard_ux import code, css, media, run_pure


def fn(name: str) -> str:
    return ds.strip_comments(ds.functions(ds.script_text())[name])


# ---- pure functions --------------------------------------------------------------------------------

def test_mute_label_follows_state_and_lock():
    assert run_pure("muteLabel(false, false)") == {"text": "Mute", "pressed": False, "disabled": False, "title": ""}
    assert run_pure("muteLabel(false, true)") == {"text": "Mute", "pressed": False, "disabled": True, "title": "unlock first"}
    # Unmute never needs the token: it stays enabled while locked
    assert run_pure("muteLabel(true, true)") == {"text": "Unmute", "pressed": True, "disabled": False, "title": ""}
    assert run_pure("muteLabel(true, false)") == {"text": "Unmute", "pressed": True, "disabled": False, "title": ""}


def test_mute_label_tolerates_odd_input():
    assert run_pure("muteLabel(undefined, undefined)")["text"] == "Mute"
    assert run_pure("muteLabel(null, 0)")["disabled"] is False


def test_the_accessible_name_names_the_service():
    assert run_pure("muteAriaLabel(false, 'orders-api')") == "Mute orders-api"
    assert run_pure("muteAriaLabel(true, 'orders-api')") == "Unmute orders-api"
    assert len(run_pure("muteAriaLabel(false, 'x'.repeat(500))")) < 80


def test_dropped_text():
    assert run_pure("[droppedText(0), droppedText(-1), droppedText(null), droppedText('5'), droppedText(2.5), droppedText(undefined)]") == [""] * 6
    assert run_pure("droppedText(1)") == "1 event dropped since the hub started"
    assert run_pure("droppedText(1234)") == "1234 events dropped since the hub started"


def test_mute_pill_text():
    assert run_pure("[mutePillText({muted: true}), mutePillText({muted: false}), mutePillText({}), mutePillText(null)]") == ["Muted", "", "", ""]


def test_muted_ids_come_from_the_mutes_answer_only():
    assert run_pure("mutedIdsOf({muted: [{service_id: 'a'}, {service_id: 'unassigned'}, {}, null, {service_id: 5}], dropped: {}})") == ["a", "unassigned"]
    assert run_pure("[mutedIdsOf(null), mutedIdsOf({}), mutedIdsOf({muted: 'x'})]") == [[], [], []]


def test_muted_incident_tag():
    assert run_pure("mutedIncidentTag({service_id: 'a'}, ['a'])") == "muted"
    assert run_pure("mutedIncidentTag({service_id: 'b'}, ['a'])") == ""
    assert run_pure("mutedIncidentTag({service_id: null}, ['unassigned'])") == "muted"     # Unassigned incidents
    assert run_pure("mutedIncidentTag({}, ['unassigned'])") == "muted"
    assert run_pure("mutedIncidentTag({service_id: 'a'}, [])") == ""
    assert run_pure("[mutedIncidentTag(null, ['a']), mutedIncidentTag({service_id: 'a'}, null), mutedIncidentTag({service_id: 'a'}, 'a')]") == ["", "", ""]


def test_toast_and_unassigned_warning_text():
    assert run_pure("muteToast('mute', 'orders-api')").startswith("Muted orders-api.")
    assert run_pure("muteToast('unmute', 'orders-api')").startswith("Unmuted orders-api.")
    assert run_pure("muteToast('other', 'x')") == ""
    text = run_pure("MUTE_UNASSIGNED_TEXT")
    assert "matches no service" in text and "dropped" in text


# ---- token rules and the lock registry --------------------------------------------------------------

def test_mute_needs_the_token_and_unmute_does_not():
    assert run_pure("[needsToken('PUT','/api/services/web/mute'), needsToken('DELETE','/api/services/web/mute'),"
                    " needsToken('GET','/api/mutes'), needsToken('PUT','/api/services/web'), needsToken('DELETE','/api/services/web')]") == [
        True, False, False, False, True]


def test_the_mute_action_is_a_registered_token_action():
    assert run_pure("[actionNeedsToken('svc-mute'), actionNeedsToken('svc-unmute')]") == [True, False]


# ---- the button -------------------------------------------------------------------------------------

def test_button_has_aria_pressed_and_a_named_label():
    body = fn("muteControls")
    assert "setAttribute('aria-pressed'" in body
    assert "muteAriaLabel(" in body and "muteLabel(" in body


def test_only_mute_carries_the_lock_attribute_unmute_stays_enabled():
    body = fn("muteControls")
    assert body.count("actionButton('svc-mute'") == 1
    assert "dataset.action" not in body and "data-action" not in body
    assert "svc-unmute" not in body
    # the unmute branch is a plain button, not an actionButton, so applyLock never disables it
    assert re.search(r"view\.pressed\s*\?\s*el\('button'", body)


def test_unassigned_confirmation_is_inline_with_focus_on_cancel():
    body = fn("muteControls")
    assert "muteConfirmRow(" in body and "muteConfirm" in body
    assert "MUTE_UNASSIGNED_TEXT" in fn("muteConfirmRow")
    assert "confirm(" not in body and "alert(" not in body and "confirm(" not in fn("muteConfirmRow")
    assert "Cancel" in fn("muteConfirmRow")
    assert "focusKey" in fn("muteConfirmRow") and "mute-cancel" in fn("muteConfirmRow")
    assert "window.confirm" not in fn("setMute") and "window.confirm" not in fn("askMute")
    assert "mute-cancel" in ds.script_text()


def test_the_mute_request_uses_put_and_delete_on_the_service_route():
    body = fn("setMute")
    assert "'PUT'" in body and "'DELETE'" in body and "/mute" in body
    assert "encodeURIComponent(" in body and "authText" in body


def test_cards_and_service_page_and_unassigned_card_show_the_control():
    assert "muteControls(" in fn("serviceCard")
    assert "muteControls(" in fn("renderMuteSlot") and "renderMuteSlot(" in fn("renderServiceHeader")
    card = fn("serviceCard")
    assert "mutePillText(" in card and "droppedText(" in card
    header = fn("renderServiceHeader")
    assert "mutePillText(" in header and "droppedText(" in header
    # builtin cards (Unassigned) get the button too: no `!s.builtin` guard around it
    assert not re.search(r"if \(!s\.builtin\)\s*actions\.append\([^)]*mute", card)


def test_markup_has_the_service_page_slots():
    page = ds.load_page()
    for ident in ("svcMute", "svcMuted", "svcDropped"):
        assert f'id="{ident}"' in page


def test_muted_incidents_carry_the_tag_on_the_overview_and_the_service_page():
    assert "mutedIncidentTag(" in fn("renderIncidents") and "mutedIncidentTag(" in fn("renderIncidentsFor")
    assert "STATE.mutedIds" in fn("renderIncidents")
    assert "'/api/mutes'" in fn("loadNavData") and "mutedIdsOf(" in fn("loadNavData")


def test_mute_state_is_text_only():
    for name in ("muteControls", "muteConfirmRow", "renderMuteSlot", "setMute", "serviceCard", "renderServiceHeader"):
        body = fn(name)
        assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write", body), name


# ---- layout -----------------------------------------------------------------------------------------

def test_touch_target_is_44px_on_a_phone():
    phone = media("max-width: 480px")
    m = re.search(r"\.mute-btn\s*\{([^}]*)\}", phone)
    assert m, ".mute-btn rule in the 480 px block"
    assert "min-height: 44px" in m.group(1) and "min-width: 44px" in m.group(1)


def test_muted_pill_has_text_not_only_colour_and_the_confirm_row_wraps():
    c = css()
    assert re.search(r"\.pill\.muted\s*\{", c)
    assert re.search(r"\.mute-confirm\s*\{[^}]*flex-basis: 100%", c)


def test_the_mute_helpers_live_in_the_pure_block_and_the_self_test_wires_them():
    pure = ds.script_text()[ds.script_text().index("/* PURE:begin */"): ds.script_text().index("/* PURE:end */")]
    wired = ds.strip_comments(ds.functions(ds.script_text())["runSelfTest"])
    for name in ("muteLabel", "muteAriaLabel", "droppedText", "mutePillText", "mutedIdsOf", "mutedIncidentTag", "muteToast"):
        assert f"function {name}(" in pure, name
        assert re.search(rf"\b{name}\b", wired), name


# ---- coverage moved out of the 200-line self-test to make room for the mute cases ------------------

def test_moved_approval_text_cases():
    assert run_pure("approvalText({ approval: { by: 'user' } })") == "approved by a user"
    assert run_pure("approvalText({ approval: { by: 'x' } })") == ""


def test_moved_due_tasks_and_route_cases():
    task = "[{ id: 'b', every: 5000, last: 0, view: '*' }]"
    assert run_pure(f"dueTasks({task}, 5000, 'rules', true)") == ["b"]
    assert run_pure("parseRoute('#/nope')") == {"view": "home"}  # an unknown hash lands on Home (demo-mode task 16)


def test_moved_text_cases():
    assert run_pure("[capText(12345, 3).length, capText(12345, 3).slice(0, 3)]") == [4, "123"]
    assert run_pure("decideText(null)") == ""
    assert run_pure("actionToast('nothing', 'p4')") == ""
