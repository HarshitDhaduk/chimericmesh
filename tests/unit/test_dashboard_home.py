"""Home view and the "Try the demo" flow (demo-mode task 16; R6.1 to R6.6).
Pure functions that do not fit the 200-line self-test live in a second block (HOME:begin to HOME:end, right after
the PURE block) and are run here through node together with the PURE block. The markup and CSS are read as text.
"""
from __future__ import annotations
import json
import re
import shutil
import subprocess
from pathlib import Path
import pytest
import dashboard_static as ds
from test_dashboard_a11y import contrast
from test_dashboard_core import FORBIDDEN_IN_PURE, cases_text, pure_block
from test_dashboard_ux import code, css, run_pure
README = Path(__file__).resolve().parents[2] / "README.md"
def home_block() -> str:
    s = ds.script_text()
    a, b = s.index("/* HOME:begin */"), s.index("/* HOME:end */")
    assert s.index("/* PURE:end */") < a < b < s.index("/* ==== SELFTEST ==== */")
    return s[a + len("/* HOME:begin */"): b]
def run_home(expr: str):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    src = "(function(){" + pure_block() + "\n" + home_block() + "\nreturn JSON.stringify(" + expr + ");})()"
    out = subprocess.run([node, "-"], input=f"process.stdout.write({src})", capture_output=True, text=True, timeout=30, check=True)
    return json.loads(out.stdout)
def view(name: str) -> str:
    page = ds.load_page()
    a = page.index(f'id="view-{name}"')
    return page[a: page.index('<div id="view-', a + 10)]
# ---- 16.1 routes and nav ------------------------------------------------------------------------------
def test_empty_hash_and_hash_slash_and_home_give_home_every_time():
    assert run_pure("['', '#/', '#/home', '#/home?closed', null, undefined].map(parseRoute)") == [{"view": "home"}] * 6
def test_overview_has_its_own_route_and_the_other_routes_are_unchanged():
    assert run_pure("parseRoute('#/overview')") == {"view": "overview"}
    assert run_pure("['#/services', '#/discovery', '#/rules'].map(parseRoute)") == [{"view": "services"}, {"view": "discovery"}, {"view": "rules"}]
    assert run_pure("parseRoute('#/services/web')") == {"view": "service", "id": "web"}
    assert run_pure("parseRoute('#/services/Bad_Id')") == {"view": "services"}
def test_an_unknown_hash_lands_on_home_and_no_flag_is_stored():
    assert run_pure("['#/nope', '#/services/web/x', '#/overview/x', '#/home/x'].map(parseRoute)") == [{"view": "home"}] * 4
    script = ds.strip_comments(ds.script_text())
    assert not re.search(r"(sessionStorage|localStorage)\.\w+\(\s*['\"]cm[._]home", script)
def test_the_route_rows_were_edited_in_place_and_the_self_test_did_not_grow():
    text = cases_text()
    assert "{ name: 'parseRoute', args: [''], expect: { view: 'home' } }" in text
    assert "{ name: 'parseRoute', args: ['#/'], expect: { view: 'home' } }" in text
    assert cases_text().count("\n") + 1 <= 200
def test_nav_lists_home_first_and_every_view_is_one_click_away():
    page = ds.load_page()
    nav = re.search(r'<nav aria-label="Views">(.*?)</nav>', page, re.S).group(1)
    assert re.findall(r'data-nav="([a-z]+)"', nav) == ["home", "overview", "services", "discovery", "rules"]
    init = ds.strip_comments(ds.section("INIT"))
    assert "here.hash = `#/${b.dataset.nav}`" in init  # one click, one hash, no special case left for overview
    assert {"home", "overview", "services", "discovery", "rules"} <= {a.get("data-view") for t, a in ds.html_parser().tags if t == "div"}
def test_nav_buttons_carry_the_tour_hook_the_design_names():
    page = ds.load_page()
    nav = re.search(r'<nav aria-label="Views">(.*?)</nav>', page, re.S).group(1)
    assert re.findall(r'data-tour="([a-z-]+)"', nav) == ["nav-home", "nav-overview", "nav-services", "nav-discovery", "nav-rules"]
    state = re.search(r"const STATE = \{.*?\};", ds.script_text(), re.S).group(0)
    for field in ("demo:", "tour: { step: 0, open: false }", "demoStart: { state: 'idle', since: 0 }"):
        assert field in state, field
def test_show_route_marks_the_page_so_the_home_view_can_replace_the_app_header():
    body = code("showRoute")
    assert "document.body.dataset.route = r.view" in body
    assert re.search(r'body\[data-route="home"\] > header', css())
def test_home_has_its_own_live_task_and_enter_hook():
    rows = re.findall(r"\{ id: '([a-z-]+)', every: (\d+), last: 0, view: '([a-z*]+)'", ds.strip_comments(ds.section("SCHEDULER")))
    assert ("home-live", "3000", "home") in rows
    assert re.search(r"ENTER\.home = ", ds.strip_comments(ds.script_text()))
# ---- 16.1 the start flow ------------------------------------------------------------------------------
def test_demo_start_state_walks_idle_starting_ready_failed_and_times_out_at_20_seconds():
    f = "demoStartState"
    assert run_home(f"{f}({{state:'idle', since:0}}, null, 5)") == {"state": "idle", "text": "", "retry": False}
    starting = {"state": "starting", "text": "Starting the sample apps...", "retry": False}
    assert run_home(f"{f}({{state:'starting', since:1000}}, {{state:'starting'}}, 2000)") == starting
    assert run_home(f"{f}({{state:'starting', since:1000}}, {{state:'off'}}, 2000)") == starting
    assert run_home(f"{f}({{state:'starting', since:1000}}, null, 2000)") == starting
    assert run_home(f"{f}({{state:'starting', since:1000}}, {{state:'starting'}}, 20999)") == starting
    assert run_home(f"{f}({{state:'starting', since:1000}}, {{state:'running'}}, 3000)") == {
        "state": "ready", "text": "The demo is ready. Opening it...", "retry": False}
    late = run_home(f"{f}({{state:'starting', since:1000}}, {{state:'starting'}}, 21000)")
    assert late["state"] == "failed" and late["retry"] is True and "20 seconds" in late["text"]
    assert run_home(f"{f}({{state:'starting', since:1000}}, {{state:'running'}}, 90000)")["state"] == "ready"  # success wins over the clock
def test_demo_start_state_shows_the_reason_in_plain_words_and_never_trusts_its_type():
    failed = run_home("demoStartState({state:'starting', since:1}, {state:'failed', reason:'no free ports'}, 5)")
    assert failed == {"state": "failed", "text": "The demo could not start: no free ports. Nothing on your machine was changed.", "retry": True}
    long = run_home("demoStartState({state:'starting', since:1}, {state:'failed', reason:'x'.repeat(900)}, 5)")
    assert len(long["text"]) < 330
    for status in ("42", "'running'", "[]", "{state: 7}", "{state:'failed', reason: {a:1}}"):
        out = run_home(f"demoStartState({{state:'starting', since:1}}, {status}, 5)")
        assert out["state"] in ("starting", "failed") and isinstance(out["text"], str)
    assert run_home("demoStartState(null, null, 5)")["state"] == "idle"
def test_failure_reason_reads_the_hub_answer():
    assert run_home("demoFailReason(503, {detail: 'the demo could not start', reason: 'port busy'})") == "port busy"
    assert run_home("demoFailReason(503, {detail: 'no free ports'})") == "no free ports"
    assert run_home("demoFailReason(429, {detail: 'the demo was stopped a moment ago', retry_after: 1.2})") == "the demo was stopped a moment ago. Try again in a moment."
    assert run_home("demoFailReason(0, null)") == "the hub did not answer"
    assert run_home("demoFailReason(400, null)") == "HTTP 400"
GOOD = ["http://127.0.0.1:8000/#/home", "http://localhost:18001/", "http://[::1]:9/x", "http://127.0.0.1/", "http://127.0.0.1:65535/"]
BAD = ["https://127.0.0.1:8000/", "http://evil.example/", "http://127.0.0.1@evil.example/", "http://u:p@127.0.0.1:8000/",
       "javascript:alert(1)", "http://127.0.0.1:0/", "http://127.0.0.1:65536/", "http://127.0.0.1:99999/", "http://127.0.0.1.evil.example/",
       "http://127.0.0.1:8000/\n", "http://127.0.0.1:8000/ x", "//evil.example/", "", "/", "http://localhost.evil.example/", "HTTP://127.0.0.1/x" + "a" * 300]
def test_validate_return_url_accepts_only_loopback_http():
    assert run_home(f"{json.dumps(GOOD)}.map(validateReturnUrl)") == GOOD
    assert run_home(f"{json.dumps(BAD)}.map(validateReturnUrl)") == ["/"] * len(BAD)
    assert run_home("[null, undefined, 42, {}, [], true].map(validateReturnUrl)") == ["/"] * 6
def test_go_to_demo_and_return_targets_are_built_from_the_checked_origin_only():
    assert run_home("demoTarget('http://127.0.0.1:41234/')") == "http://127.0.0.1:41234/#/overview"
    assert run_home("demoTarget('http://127.0.0.1:41234/#/x?y')") == "http://127.0.0.1:41234/#/overview"
    assert run_home(f"{json.dumps(BAD)}.map(demoTarget)") == [""] * len(BAD)
    assert run_home("returnTarget('http://127.0.0.1:8000/#/home')") == "http://127.0.0.1:8000/#/home?closed"
    assert run_home("returnTarget('http://evil.example/')") == "/#/home?closed"
    assert run_home("returnTarget(null)") == "/#/home?closed"
    assert run_home("homeClosedFlag('#/home?closed')") is True
    assert run_home("['#/home', '', '#/overview?closed', null].map(homeClosedFlag)") == [False] * 4
def test_go_to_demo_checks_the_url_again_before_it_moves_the_tab():
    body = code("goToDemo")
    assert "demoTarget(" in body and "here.assign(" in body
    assert "if (!target)" in body
def test_start_flow_posts_polls_every_500_ms_and_stops_on_ready_or_failed():
    body = code("startDemo")
    assert "request('POST', '/api/demo/start')" in body and "request('GET', '/api/demo/status')" in body
    assert "DEMO_POLL_MS" in body and "demoStartState(" in body and "goToDemo(" in body
    assert run_home("DEMO_POLL_MS") == 500 and run_home("DEMO_TIMEOUT_MS") == 20000
    assert "innerHTML" not in body
def test_demo_routes_get_the_intent_header_and_nothing_else_does():
    body = code("request")
    assert "X-Chimericmesh-Intent" in body and "'demo'" in body
    assert "method === 'POST' && DEMO_INTENT_PATH.test(path)" in body
    assert "const DEMO_INTENT_PATH = /^\\/api\\/demo\\/(start|stop|exit)$/;" in ds.script_text()
def test_exit_demo_stops_the_demo_then_goes_back_to_the_real_home():
    body = code("exitDemo")
    assert "request('POST', '/api/demo/exit')" in body and "returnTarget(" in body and "here.assign(" in body
def test_the_empty_scan_try_the_demo_button_starts_the_demo():
    body = code("renderDiscovery")
    assert "startDemo()" in body and "'Try the demo'" in body
    assert "here.hash = '#/home'; }, 'ghost')); // Home owns" not in body
def test_the_closed_message_is_shown_once_and_the_hash_is_cleaned():
    body = code("showRoute")  # the hash is read next to parseRoute(here.hash), the only place allowed to read it
    assert "parseRoute(here.hash), closed = homeClosedFlag(here.hash)" in body
    assert "Demo closed. Your data was not touched." in ds.script_text() and "HOME_COPY.closed" in body
    assert "history.replaceState(null, '', '#/home')" in body
    assert "aria-disabled" not in ds.script_text()  # R2.4: locked buttons are disabled, never aria-disabled; busy uses data-busy
def test_home_shows_the_demo_status_as_the_hub_reports_it_with_no_wait_after_a_close():
    # The demo hub now ends within a second of Exit (see test_demo_exit_processes.py), so the page needs no 30 s
    # "settling" window that hid a demo the real hub still reported as running.
    s = ds.script_text()
    assert "homeClosedAt" not in s and "settling" not in s
    assert "const run = d.value && d.value.state === 'running' && loopbackOrigin(d.value.url)" in code("loadHome")
# ---- 16.2 content -------------------------------------------------------------------------------------
def test_home_has_one_h1_and_headings_that_never_skip_a_level():
    seg = view("home")
    levels = [int(m) for m in re.findall(r"<h([1-6])\b", seg)]
    assert levels.count(1) == 1 and levels[0] == 1
    for prev, cur in zip(levels, levels[1:]):
        assert cur <= prev + 1, levels
    assert seg.index("<h1") < seg.index("<h2")
def test_every_home_section_is_named_by_its_own_h2():
    seg = view("home")
    ids = set(re.findall(r'\bid="([^"]+)"', ds.load_page()))
    sections = re.findall(r'<section\b[^>]*aria-labelledby="([^"]+)"', seg)
    assert len(sections) == 4
    for sid in sections:
        assert sid in ids and re.search(rf'<h2\b[^>]*\bid="{sid}"', seg), sid
def test_home_headings_are_nouns_and_in_the_planned_order():
    seg = view("home")
    h2 = [re.sub(r"<[^>]+>", "", t).strip() for t in re.findall(r"<h2\b[^>]*>(.*?)</h2>", seg, re.S)]
    assert h2 == ["From log line to fix in three steps", "What this hub has seen", "Install in one command", "Try the sample apps first"]
def test_home_buttons_are_named_with_a_verb_and_an_object():
    seg = view("home")
    names = [re.sub(r"<[^>]+>", "", t).strip() for t in re.findall(r"<button\b[^>]*>(.*?)</button>", seg, re.S)]
    for want in ("Try the demo", "Connect my apps", "Open app"):
        assert want in names, want
    assert names.count("Try the demo") == 2  # the hero and the closing call, one action twice a screen at most
    assert re.search(r'<button\b[^>]*id="homeDemo"[^>]*>\s*Try the demo\s*</button>', seg)
    assert re.search(r'<button\b[^>]*data-go="overview"[^>]*>\s*Open app\s*</button>', seg)
    assert re.search(r'<button\b[^>]*data-go="discovery"[^>]*>\s*Connect my apps\s*</button>', seg)
def test_the_hero_says_what_the_product_does_in_one_sentence():
    seg = view("home")
    h1 = re.sub(r"<[^>]+>", "", re.search(r"<h1\b[^>]*>(.*?)</h1>", seg, re.S).group(1)).strip()
    assert h1 == "Let your AI agent read the logs your old servers still send."
    lead = re.sub(r"<[^>]+>", "", re.search(r'<p class="hm-lead"[^>]*>(.*?)</p>', seg, re.S).group(1))
    for word in ("Syslog", "IRC", "Telnet", "MCP", "approve"):
        assert word in lead, word
def test_no_picture_but_inline_markup_and_no_third_party_asset():
    page = ds.load_page()
    assert "<img" not in page and "url(" not in css()
    assert "http://" not in page and "https://" not in page
    seg = view("home")
    assert seg.count("<svg") >= 1 and 'role="img"' in seg
    assert '<symbol id="ghost"' in page
def test_the_hero_frame_is_one_labelled_picture_not_a_set_of_fake_buttons():
    seg = view("home")
    frame = re.search(r'<div class="hm-frame"[^>]*>', seg).group(0)
    assert 'role="img"' in frame and "aria-label=" in frame
    inner = seg[seg.index(frame): seg.index("</div><!-- /hm-frame -->")]
    assert "<button" not in inner and "<a " not in inner
def test_install_commands_equal_the_readme():
    text = README.read_text(encoding="utf-8")
    block = text[text.index("### Install"): text.index("### From a checkout")]
    want = [ln.strip() for ln in block.splitlines() if re.match(r"^(pipx|uvx) ", ln.strip())]
    assert len(want) == 4
    got = run_home("HOME_INSTALL.map((c) => c.cmd)")
    assert got == want
    assert run_home("HOME_INSTALL.map((c) => c.id)") == ["pipx-git", "uvx-git", "pipx-pypi", "uvx-pypi"]
def test_mcp_snippet_equals_the_readme_block_for_the_installed_package():
    text = README.read_text(encoding="utf-8")
    start = text.index("no `PYTHONPATH` is needed:")
    block = text[start: text.index("```", text.index("```json", start) + 7)]
    want = json.loads(block[block.index("{"):])
    assert json.loads(run_home("HOME_MCP")) == want
def test_the_page_never_holds_a_literal_url_so_the_no_external_origin_test_stays_strict():
    src = home_block()
    assert "http://" not in src and "https://" not in src
    assert re.search(r"git\+\$\{|'git\+' \+|GIT_PREFIX", src)
def test_home_copy_is_short_and_plain():
    copy = run_home("HOME_COPY")
    assert copy
    for key, text in copy.items():
        assert isinstance(text, str) and 0 < len(text) <= 160, key
        assert not re.search(r"\b(leverage|robust|seamless|delve|cutting-edge|unlock the power)\b", text, re.I), key
        assert "!" not in text.replace("!help", ""), key
def test_live_strip_counts_what_the_hub_reports_and_says_what_to_do_next():
    f = "homeStripItems"
    assert run_home(f"{f}({{total_events: 1234567, open_incidents: 2}}, [{{id:'a'}}, {{id:'b'}}, {{id:'unassigned', builtin:true}}])") == [
        {"label": "Events seen", "value": "1,234,567"}, {"label": "Open incidents", "value": "2"}, {"label": "Services", "value": "2"}]
    assert run_home(f"{f}(null, null)") == [{"label": "Events seen", "value": "0"}, {"label": "Open incidents", "value": "0"}, {"label": "Services", "value": "0"}]
    assert run_home(f"{f}({{total_events: 'x', open_incidents: -4}}, 'no')")[1]["value"] == "0"
    note = "homeStripNote"
    assert "demo" in run_home(f"{note}({{total_events: 0, open_incidents: 0}}, [])")
    assert "2 open incidents" in run_home(f"{note}({{total_events: 9, open_incidents: 2}}, [])")
    assert "1 open incident " in run_home(f"{note}({{total_events: 9, open_incidents: 1}}, [])")
    assert "Open app" in run_home(f"{note}({{total_events: 9, open_incidents: 1}}, [])")
    assert run_home(f"{note}(null, null)") == run_home(f"{note}({{total_events: 0, open_incidents: 0}}, [])")
def test_demo_hint_always_names_the_next_tap():
    f = "demoHint"
    assert "Waiting" in run_home(f"{f}(0, 0)")
    assert "Review" in run_home(f"{f}(1, 1)")
    assert "Open an incident" in run_home(f"{f}(2, 0)")
    assert run_home(f"{f}('x', null)") == run_home(f"{f}(0, 0)")
def test_home_block_touches_no_browser_global():
    body = ds.strip_comments(home_block())
    for pat in FORBIDDEN_IN_PURE:
        assert not re.search(pat, body), pat
def test_every_home_function_is_pure_and_not_in_the_pure_block_so_the_self_test_cap_holds():
    names = set(ds.functions(home_block()))
    assert {"demoStartState", "validateReturnUrl", "demoTarget", "returnTarget", "homeClosedFlag", "demoFailReason",
            "homeStripItems", "homeStripNote", "demoHint"} <= names
    assert not names & set(ds.functions(pure_block()))
# ---- 16.2 demo banner ---------------------------------------------------------------------------------
def test_demo_banner_is_a_labelled_region_with_an_exit_button_and_is_hidden_until_the_hub_says_demo():
    page = ds.load_page()
    banner = re.search(r'<div id="demoBanner"[^>]*>', page).group(0)
    assert 'role="region"' in banner and 'aria-label="Demo mode"' in banner and " hidden" in banner
    seg = page[page.index('id="demoBanner"'): page.index("</div><!-- /demoBanner -->")]
    assert re.search(r'<button\b[^>]*id="demoExit"[^>]*data-tour="exit-demo"[^>]*>\s*Exit demo\s*</button>', seg)
    assert 'id="demoHint"' in seg and "Demo mode" in seg
    assert page.index('id="demoBanner"') < page.index("<header>")
    assert "STATE.demo" in code("renderDemoBanner") and "demoHint(" in code("renderDemoBanner")
# ---- 16.2 look and feel -------------------------------------------------------------------------------
def media_spans(text: str, query: str) -> list[tuple[int, int]]:
    spans, start = [], 0
    while True:
        i = text.find(f"@media ({query})", start)
        if i < 0:
            return spans
        j = text.index("{", i)
        depth, k = 0, j
        while True:
            depth += text[k] == "{"
            depth -= text[k] == "}"
            if depth == 0:
                break
            k += 1
        spans.append((j, k))
        start = k
def test_every_home_animation_and_transition_waits_for_no_preference():
    c = css()
    spans = media_spans(c, "prefers-reduced-motion: no-preference")
    assert spans
    hits = list(re.finditer(r"\b(animation[a-z-]*|transition[a-z-]*)\s*:", c))
    assert hits
    for m in hits:
        assert any(a < m.start() < b for a, b in spans), m.group(0) + " at " + c[max(0, m.start() - 60): m.start()].replace("\n", " ")
    assert "scroll-behavior" not in c
def test_home_fits_a_390_px_phone_with_one_column_and_44_px_targets():
    c = css()
    assert re.search(r"@media \(max-width: 480px\)", c)
    assert re.search(r"\.hm button[^{]*\{[^}]*min-height: 44px", c), "touch targets"
    assert re.search(r"@media \(max-width: 860px\) \{\s*\.hm-hero-grid \{ grid-template-columns: minmax\(0, 1fr\); \}", c)
    assert re.search(r"@media \(max-width: 480px\) \{[^@]*\.hm-cta button \{ flex: 1 1 100%; \}", c)
    assert "overflow-wrap" in c[c.index(".hm "): c.index(".hm ") + 4000] or "overflow-wrap: anywhere" in c
def test_home_text_colours_reach_aa_contrast_on_the_grounds_they_sit_on():
    c = css()
    var = dict(re.findall(r"--([a-z]+): (#[0-9a-fA-F]{6})", c))
    home_grounds = [var["bg"], var["panel"], "#0f0d17", "#08070d", "#1d1433"]
    for fg in ("ink", "dim", "ghost", "amber", "violet", "ember"):
        for bg in home_grounds:
            assert contrast(var[fg], bg) >= 4.5, (fg, bg)
    assert contrast(var["bg"], var["ember"]) >= 4.5 and contrast(var["bg"], var["ghost"]) >= 4.5
    assert contrast(var["amber"], "#2a1d08") >= 4.5  # the demo banner
def test_home_hides_the_app_chrome_it_does_not_need_but_keeps_the_demo_banner():
    c = css()
    m = re.search(r'body\[data-route="home"\] > header[^{]*\{([^}]*)\}', c)
    assert m and "display: none" in m.group(1)
    assert "demo-banner" in c and "position: sticky" in c[c.index(".demo-banner"): c.index(".demo-banner") + 400]
def test_copy_buttons_use_the_clipboard_with_a_select_fallback_and_say_what_happened():
    body = code("copyText")
    assert "navigator.clipboard" in body and "writeText(" in body and "selectAllChildren(" in body
    assert "textContent" in body
def test_the_home_view_adds_no_sink_and_no_storage():
    body = code("renderHome") + code("startDemo") + code("exitDemo") + code("copyText")
    for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "localStorage", "sessionStorage", "eval("):
        assert bad not in body, bad
def test_selftest_still_renders_a_pass_line_in_home_markup_free_mode():
    assert 'id="selftest"' in ds.load_page()
