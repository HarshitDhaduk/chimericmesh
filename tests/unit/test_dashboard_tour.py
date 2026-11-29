"""Guided tour (demo-mode task 17; R7.1 to R7.5).
The pure part of the tour (steps, reducer, storage text) sits in a third block (TOUR:begin to TOUR:end, after HOME:end)
so the in-page self-test stays under its 200-line cap. It is run here through node with the PURE and HOME blocks.
The markup, CSS and DOM code are read as text. The last test serves the page from a demo hub.
"""
from __future__ import annotations
import json
import re
import shutil
import subprocess
import pytest
import dashboard_static as ds
from test_dashboard_core import cases_text, pure_block
from test_dashboard_home import home_block
from test_dashboard_ux import code, css, media
def tour_block() -> str:
    s = ds.script_text()
    a, b = s.index("/* TOUR:begin */"), s.index("/* TOUR:end */")
    assert s.index("/* HOME:end */") < a < b < s.index("/* ==== SELFTEST ==== */")
    return s[a + len("/* TOUR:begin */"): b]
def run_tour(expr: str):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    src = "(function(){" + pure_block() + "\n" + home_block() + "\n" + tour_block() + "\nreturn JSON.stringify(" + expr + ");})()"
    out = subprocess.run([node, "-"], input=f"process.stdout.write({src})", capture_output=True, text=True, timeout=30, check=True)
    return json.loads(out.stdout)
def data_tour_values() -> set[str]:
    return {a["data-tour"] for _, a in ds.html_parser().tags if a.get("data-tour")}
# ---- steps -------------------------------------------------------------------------------------------
def test_there_are_seven_steps_with_the_fields_the_design_names():
    steps = run_tour("TOUR_STEPS")
    assert len(steps) == 7
    for s in steps:
        assert set(s) == {"id", "view", "target", "title", "body"}, s
        assert all(isinstance(s[k], str) and s[k] for k in s)
    assert len({s["id"] for s in steps}) == 7
def test_every_body_is_at_most_200_characters_and_every_title_at_most_40():
    for s in run_tour("TOUR_STEPS"):
        assert len(s["body"]) <= 200, s["id"]
        assert len(s["title"]) <= 40, s["id"]
def test_every_target_is_a_data_tour_value_in_the_markup():
    present = data_tour_values()
    for s in run_tour("TOUR_STEPS"):
        assert s["target"] in present, s["target"]
def test_the_steps_follow_the_requirement_order_and_cover_the_whole_app():
    steps = run_tour("TOUR_STEPS")
    assert [s["view"] for s in steps] == ["overview", "overview", "services", "discovery", "overview", "service", "rules"]
    assert [s["target"] for s in steps] == ["nav-overview", "incidents", "nav-services", "nav-discovery", "proposals", "mute", "exit-demo"]
    text = " ".join(s["body"] for s in steps)
    for word in ("ChimericBot", "Approve", "Deny", "Discovery", "Mute", "Rules", "Exit demo"):
        assert word in text, word
def test_every_step_names_its_next_action_with_a_verb():
    for s in run_tour("TOUR_STEPS"):
        assert re.search(r"\b(Open|Click|Press|Type|Read|Run|Look|Tap|Pick)\b", s["body"], re.I), s["id"]
def test_no_step_text_has_markup_or_a_token():
    for s in run_tour("TOUR_STEPS"):
        for v in s.values():
            assert "<" not in v and ">" not in v and "token" not in v.lower()
# ---- reducer -----------------------------------------------------------------------------------------
def reduce(state: dict, action: dict):
    return run_tour(f"tourReduce({json.dumps(state)}, {json.dumps(action)})")
OPEN = {"step": 0, "open": True}
def test_next_and_back_move_one_step_and_stop_at_the_ends():
    assert reduce(OPEN, {"type": "next"}) == {"step": 1, "open": True}
    assert reduce({"step": 3, "open": True}, {"type": "back"}) == {"step": 2, "open": True}
    assert reduce(OPEN, {"type": "back"}) == OPEN
    assert reduce({"step": 6, "open": True}, {"type": "next"}) == {"step": 6, "open": True}
def test_skip_hides_and_keeps_the_step_and_show_brings_it_back():
    assert reduce({"step": 4, "open": True}, {"type": "skip"}) == {"step": 4, "open": False}
    assert reduce({"step": 4, "open": False}, {"type": "show"}) == {"step": 4, "open": True}
def test_a_closed_tour_ignores_next_back_and_route():
    closed = {"step": 2, "open": False}
    for a in ({"type": "next"}, {"type": "back"}, {"type": "route", "view": "discovery"}):
        assert reduce(closed, a) == closed
def test_reaching_the_view_of_the_next_step_advances_once():
    assert reduce({"step": 1, "open": True}, {"type": "route", "view": "services"}) == {"step": 2, "open": True}
    assert reduce({"step": 2, "open": True}, {"type": "route", "view": "discovery"}) == {"step": 3, "open": True}
    assert reduce({"step": 3, "open": True}, {"type": "route", "view": "overview"}) == {"step": 4, "open": True}
    assert reduce({"step": 4, "open": True}, {"type": "route", "view": "service"}) == {"step": 5, "open": True}
    assert reduce({"step": 5, "open": True}, {"type": "route", "view": "rules"}) == {"step": 6, "open": True}
def test_a_route_that_is_not_the_next_step_changes_nothing():
    for st, view in ((0, "overview"), (1, "overview"), (1, "discovery"), (2, "services"), (6, "rules"), (2, "home"), (0, "bogus")):
        s = {"step": st, "open": True}
        assert reduce(s, {"type": "route", "view": view}) == s, (st, view)
def test_the_reducer_is_pure_and_total_on_bad_input():
    assert run_tour("(() => { const s = {step: 1, open: true}; tourReduce(s, {type: 'next'}); return s; })()") == {"step": 1, "open": True}
    for st in ("null", "undefined", "5", "'x'", "{}", "{step: -3, open: true}", "{step: 99, open: true}", "{step: 1.5, open: 'yes'}", "[]"):
        out = run_tour(f"tourReduce({st}, {{type: 'next'}})")
        assert isinstance(out["step"], int) and 0 <= out["step"] <= 6 and isinstance(out["open"], bool)
    for ac in ("null", "undefined", "7", "{}", "{type: 'explode'}", "{type: 'route'}", "{type: 'route', view: 5}"):
        out = run_tour(f"tourReduce({{step: 2, open: true}}, {ac})")
        assert out == {"step": 2, "open": True}
def test_walking_next_seven_times_visits_every_step_once():
    assert run_tour("(() => { let s = {step: 0, open: true}; const seen = [s.step]; for (let i = 0; i < 9; i++) { s = tourReduce(s, {type: 'next'}); seen.push(s.step); } return seen; })()") == [0, 1, 2, 3, 4, 5, 6, 6, 6, 6]
# ---- what to outline, and the lock note --------------------------------------------------------------
def test_on_the_step_view_only_the_target_is_outlined():
    assert run_tour("tourTargets(1, 'overview')") == ["incidents"]
    assert run_tour("tourTargets(5, 'service')") == ["mute"]
    assert run_tour("tourTargets(2, 'service')") == ["nav-services"]  # an app page counts as Services for the nav
def test_off_the_step_view_the_nav_button_that_leads_there_is_outlined_too():
    assert run_tour("tourTargets(4, 'discovery')") == ["proposals", "nav-overview"]
    assert run_tour("tourTargets(5, 'overview')") == ["mute", "nav-services"]
    assert run_tour("tourTargets(6, 'service')") == ["exit-demo", "nav-rules"]
    assert run_tour("tourTargets(0, 'home')") == ["nav-overview"]
def test_targets_are_total_on_bad_input():
    for a in ("-1, 'overview'", "99, 'overview'", "null, null", "'x', 5"):
        out = run_tour(f"tourTargets({a})")
        assert isinstance(out, list) and all(isinstance(x, str) for x in out)
def test_a_locked_step_says_so_and_names_the_unlock_step():
    for sid in ("discovery", "proposal", "mute"):
        note = run_tour(f"tourLockNote('{sid}', true)")
        assert "Unlock to approve" in note and "locked" in note.lower()
        assert run_tour(f"tourLockNote('{sid}', false)") == ""
    for sid in ("overview", "incident", "services", "exit", "bogus"):
        assert run_tour(f"tourLockNote('{sid}', true)") == ""
def test_the_scheduler_keeps_the_outline_on_targets_drawn_late():
    sched = ds.strip_comments(ds.section("SCHEDULER"))
    assert re.search(r"id: 'tour-mark', every: 1000, last: 0, view: '\*', run: \(\) => tourMark\(\)", sched)
    body = ds.strip_comments(fns_all()["tourMark"])
    # the 1 s pass scrolls only once, right after a route change, when the target first shows up
    assert "tourScrollNext" in body and "tourScrollNext = false" in body
    assert "tourScrollNext = true" in ds.strip_comments(fns_all()["tourRoute"])
    assert re.search(r"if \(first && \(focusTitle \|\| tourScrollNext\)\)", ds.strip_comments(fns_all()["tourRender"]))  # a target already on screen at route time
# ---- labels and storage text -------------------------------------------------------------------------
def test_labels_count_the_step_and_turn_the_last_next_into_exit_demo():
    assert run_tour("tourLabels({step: 0, open: true})") == {"counter": "Step 1 of 7", "next": "Next", "backDisabled": True, "last": False}
    assert run_tour("tourLabels({step: 6, open: true})") == {"counter": "Step 7 of 7", "next": "Exit demo", "backDisabled": False, "last": True}
    assert run_tour("tourLabels(null)")["counter"] == "Step 1 of 7"
def test_the_saved_text_holds_only_step_and_open_and_garbage_gives_a_fresh_open_tour():
    assert run_tour("tourSerialize({step: 3, open: false, token: 'secret', extra: 1})") == '{"step":3,"open":false}'
    assert run_tour("tourParse('{\"step\":3,\"open\":false}')") == {"step": 3, "open": False}
    fresh = {"step": 0, "open": True}
    for raw in ("null", "undefined", "''", "'nope'", "'{'", "'[]'", "'5'", "'{\"step\":9,\"open\":true}'", "'{\"step\":\"2\",\"open\":true}'", "'{\"step\":1,\"open\":\"yes\"}'", "'{\"step\":-1,\"open\":true}'", "'{\"step\":1}'", "5"):
        assert run_tour(f"tourParse({raw})") == fresh, raw
    assert run_tour("tourParse(tourSerialize({step: 5, open: true}))") == {"step": 5, "open": True}
def test_the_tour_block_is_pure():
    from test_dashboard_core import FORBIDDEN_IN_PURE
    text = ds.strip_comments(tour_block())
    for pat in FORBIDDEN_IN_PURE:
        assert not re.search(pat, text), pat
# ---- markup ------------------------------------------------------------------------------------------
def panel() -> str:
    page = ds.load_page()
    a = page.index('<aside id="tour"')
    return page[a: page.index("</aside>", a)]
def test_the_panel_is_a_labelled_region_with_a_focusable_title_and_a_polite_live_area():
    seg = panel()
    assert re.search(r'<aside id="tour"[^>]*aria-label="Demo tour"[^>]*role="region"|<aside id="tour"[^>]*role="region"[^>]*aria-label="Demo tour"', seg)
    assert re.search(r'<h2 id="tourTitle" tabindex="-1">', seg)
    assert re.search(r'id="tourLive"[^>]*aria-live="polite"|aria-live="polite"[^>]*id="tourLive"', seg)
    for ident in ("tourBack", "tourNext", "tourSkip", "tourCount", "tourBody"):
        assert f'id="{ident}"' in seg, ident
    assert re.search(r'<aside id="tour"[^>]*\bhidden\b', seg)
    assert seg.count("<button") == 3 and all('type="button"' in b for b in re.findall(r"<button[^>]*>", seg))
def test_show_tour_is_a_button_in_the_demo_banner_next_to_exit_and_starts_hidden():
    page = ds.load_page()
    banner = page[page.index('id="demoBanner"'): page.index("<!-- /demoBanner -->")]
    assert re.search(r'<button[^>]*id="tourShow"[^>]*\bhidden\b[^>]*>\s*Show tour\s*</button>', banner)
    assert banner.index('id="tourShow"') < banner.index('id="demoExit"')
def test_the_new_targets_sit_on_the_panels_and_the_mute_host():
    page = ds.load_page()
    for tid, target in (("incPanel", "incidents"), ("propPanel", "proposals"), ("svcMute", "mute")):
        assert re.search(rf'id="{tid}"[^>]*data-tour="{target}"|data-tour="{target}"[^>]*id="{tid}"', page), tid
def test_the_panel_has_no_inline_handler_style_or_external_resource():
    seg = panel()
    assert not re.search(r"\son\w+=|style=|https?://", seg)
# ---- CSS ---------------------------------------------------------------------------------------------
def test_the_highlight_is_an_outline_and_pulses_only_when_motion_is_allowed():
    c = css()
    assert re.search(r"\.tour-target\s*\{[^}]*outline:", c)
    block = media("prefers-reduced-motion: no-preference")
    assert "tour-target" in block and "animation" in block
    plain = re.sub(re.escape(block), "", c)
    assert not re.search(r"\.tour-target[^{]*\{[^}]*animation", plain)
def test_the_panel_fits_a_phone_and_leaves_room_below_the_page():
    c = css()
    assert re.search(r"#tour\s*\{[^}]*position:\s*fixed", c)
    assert re.search(r"#tour\s*\{[^}]*max-width:\s*calc\(100vw", c.replace("\n", " ")) or "max-width: min(" in c
    assert re.search(r"body\.tour-open\s*\{[^}]*padding-bottom", c)
    assert re.search(r"#tour button\s*\{[^}]*min-height:\s*44px", c)
    # the outlined target scrolls clear of the fixed panel, on a phone too
    assert re.search(r"body\.tour-open \.tour-target\s*\{[^}]*scroll-margin-bottom:", c)
    assert re.search(r"@media \(max-width: 640px\) \{ #tour \{[^}]*\}.*?body\.tour-open \.tour-target\s*\{[^}]*scroll-margin-bottom:", c)
def test_getting_started_is_hidden_while_the_tour_is_open():
    assert re.search(r"body\.tour-open #guide\s*\{[^}]*display:\s*none", css())
# ---- behaviour (text of the DOM code) -----------------------------------------------------------------
def tour_code() -> str:
    names = ("tourApply", "tourDispatch", "tourRender", "tourRoute", "tourStart", "wireTour", "tourSave", "tourLoad", "tourHighlight", "tourMark", "tourMarks", "tourScroll")
    f = fns_all()
    return "\n".join(ds.strip_comments(f[n]) for n in names)
def fns_all() -> dict[str, str]:
    return ds.functions(ds.script_text())
def test_the_dom_code_uses_text_nodes_only_and_the_tour_key_never_the_token():
    body = tour_code()
    for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "localStorage", "storedToken", "TOKEN_KEY", "authHeaders"):
        assert bad not in body, bad
    assert "textContent" in body
    assert re.search(r"const TOUR_KEY = 'cm_tour';", ds.strip_comments(ds.script_text()))
    for m in re.finditer(r"sessionStorage\.(\w+)\(([^)]*)\)", body):
        assert m.group(2).startswith("TOUR_KEY"), m.group(0)
def test_each_step_moves_focus_to_the_title_and_the_live_text_is_set_before():
    body = ds.strip_comments(fns_all()["tourRender"]) + ds.strip_comments(fns_all()["tourApply"])
    assert "$('tourTitle').focus(" in body
    assert "tourLive" in body or "tourBody" in body
def test_escape_in_the_panel_skips_the_tour_and_returns_focus_to_show_tour():
    body = ds.strip_comments(fns_all()["wireTour"])
    assert "'Escape'" in body and "'skip'" in body and "tourShow" in body
def test_the_last_next_button_clicks_the_real_exit_button():
    body = ds.strip_comments(fns_all()["wireTour"])
    assert "demoExit" in body and ".click()" in body
def test_the_page_starts_the_tour_only_for_the_demo_and_follows_every_route():
    assert "tourStart()" in ds.strip_comments(fns_all()["loadUiConfig"])
    assert "STATE.demo" in ds.strip_comments(fns_all()["tourStart"])
    assert "tourRoute(" in ds.strip_comments(fns_all()["showRoute"])
    assert "wireTour()" in ds.strip_comments(fns_all()["init"])
def test_the_highlight_is_removed_before_it_is_placed_and_motion_is_not_forced():
    body = ds.strip_comments(fns_all()["tourHighlight"]) + ds.strip_comments(fns_all()["tourScroll"])
    assert "classList.remove('tour-target')" in body and "classList.add('tour-target')" in body
    assert "prefers-reduced-motion" in body
    assert "matchMedia('(max-width: 640px)').matches ? 'start' : 'nearest'" in body  # on a phone the panel covers the lower half
def test_the_self_test_did_not_grow_and_tour_functions_are_not_in_it():
    cases = cases_text()
    assert cases.count("\n") + 1 <= 200
    assert "tourReduce" not in cases
# ---- integration: the demo hub serves a page with every target -----------------------------------------
def test_a_demo_hub_serves_ui_config_demo_true_and_a_page_with_every_tour_target(tmp_path):
    from fastapi.testclient import TestClient
    from demo_helpers import FakeSpawner, make_home
    from chimericmesh.api import build_registry, create_app
    from chimericmesh.demo.config import DemoConfig
    from chimericmesh.demo.ports import DemoPorts
    from chimericmesh.store import Store
    home = make_home(tmp_path, "chimericmesh-demo-tour")
    cfg = DemoConfig(return_url="http://127.0.0.1:8000/#/home", home=str(home), ports=DemoPorts(41001, 41002, 41003, 41004, 41005),
                     spawner=FakeSpawner(), exit_hook=lambda: None)
    store = Store.open(":memory:", registry=build_registry())
    try:
        app = create_app(store=store, start_listeners=False, enforce_access=False, demo=cfg)
        client = TestClient(app, base_url="http://127.0.0.1")
        assert client.get("/api/ui-config").json()["demo"] is True
        page = client.get("/").text
    finally:
        store.close()
    served = set(re.findall(r'data-tour="([a-z-]+)"', page))
    for s in run_tour("TOUR_STEPS"):
        assert s["target"] in served, s["target"]
    assert 'id="tour"' in page
