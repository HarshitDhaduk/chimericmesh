"""UI polish after 0.2.0: every Copy button says Copied or Copy failed itself; a hidden live region speaks.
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
# ---- 4. Copy buttons answer in place ----------------------------------------------------------------------
def test_copy_feedback_labels_the_button_and_says_it_to_screen_readers():
    assert run_home("COPY_RESET_MS") == 2000
    ok, bad = run_home("[copyFeedback(true), copyFeedback(false)]")
    assert ok["label"] == "Copied" and bad["label"] == "Copy failed"
    assert ok["say"] and "Ctrl+C" in bad["say"]
def test_copy_text_writes_the_button_and_puts_it_back_after_two_seconds():
    body = code("copyText")
    assert "button.textContent = f.label" in body and "live.textContent = f.say" in body
    assert "COPY_RESET_MS" in body and "button.textContent = 'Copy'" in body
    assert "selectAllChildren(node)" in body
def test_the_visible_copied_line_is_gone_and_a_hidden_live_region_remains():
    home = view_home()
    assert '<p id="homeCopyMsg" class="vh" role="status" aria-live="polite"></p>' in home
    assert re.search(r"\.vh \{[^}]*clip-path: inset\(50%\)", css())
def test_every_copy_button_in_the_page_uses_the_same_helper():
    wire = code("wireHome")
    assert "copyText(c.cmd, node, document.querySelector(`[data-copy=\"${c.id}\"]`), msg)" in wire or \
        "copyText(c.cmd, node, btn, msg)" in wire
    assert "copyText(HOME_MCP, $('homeMcp'), $('copyMcp'), msg)" in wire
    perm = code("copyPermissions")
    assert "copyText(text, pre, $('permCopy'), $('permCopyMsg'))" in perm
    assert "'Copied'" not in perm
    assert '<span id="permCopyMsg" class="vh" role="status" aria-live="polite"></span>' in ds.load_page()
    assert ds.load_page().count(">Copy</button>") == 6
