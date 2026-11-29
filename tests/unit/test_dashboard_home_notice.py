"""UI polish after 0.2.0: the Home notice (Demo closed) can be dismissed and hides itself.
Pure helpers run through node (HOME block); markup, CSS and DOM code are read as text."""
from __future__ import annotations
import re
from pathlib import Path
import dashboard_static as ds
from test_dashboard_home import run_home
from test_dashboard_ux import code, css
ROOT = Path(__file__).resolve().parents[2]
def view_home() -> str:
    page = ds.load_page()
    a = page.index('id="view-home"')
    return page[a: page.index('<div id="view-', a + 10)]
# ---- 1. the "Demo closed" notice can be dismissed and hides itself -------------------------------------
def test_the_home_notice_has_a_dismiss_button_next_to_its_live_text():
    home = view_home()
    box = re.search(r'<div id="homeNote" class="hm-notice hm-wrap" hidden>(.*?)</div>', home, re.S)
    assert box, "the notice is a hidden container until there is something to say"
    inner = box.group(1)
    assert '<p id="homeNoteText" role="status"></p>' in inner
    assert re.search(r'<button[^>]*id="homeNoteClose"[^>]*aria-label="Dismiss"[^>]*>×</button>', inner)
    assert 'type="button"' in re.search(r'<button[^>]*id="homeNoteClose"[^>]*>', inner).group(0)
def test_the_notice_hides_after_eight_seconds_unless_hovered_or_focused():
    assert run_home("NOTICE_HIDE_MS") == 8000
    arm = code("armHomeNote")
    assert "setTimeout(" in arm and "NOTICE_HIDE_MS" in arm
    assert "matches(':hover')" in arm and "contains(document.activeElement)" in arm
def test_a_dismissed_notice_stays_gone_on_re_render_and_reload():
    body = code("dismissHomeNote")
    assert "homeNote = ''" in body and "clearTimeout(homeNoteTimer)" in body and ".hidden = true" in body
    render = code("showHomeNote")
    assert "$('homeNoteText').textContent = homeNote" in render and "hidden = !homeNote" in render
    assert "$('homeNoteClose').onclick" in code("wireHome")
    # reload: the ?closed flag is removed from the address as soon as it is read
    assert "history.replaceState(null, '', '#/home')" in code("showRoute")
def test_the_notice_container_honours_hidden_and_the_close_button_is_a_44px_target():
    styles = css()
    assert ".hm-notice[hidden] { display: none; }" in styles
    assert ".hm-notice:empty" not in styles
    assert re.search(r"\.hm button\.hm-x \{[^}]*min-width: 44px[^}]*font-size: 1\.3rem", styles)  # beats .hm button.small
