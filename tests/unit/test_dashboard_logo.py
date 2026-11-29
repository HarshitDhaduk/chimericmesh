"""UI polish after 0.2.0: Home uses the app header logo; the ghost mascot stays elsewhere.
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
# ---- 2. one logo ----------------------------------------------------------------------------------------
LOGO = '<span>CHIMERIC</span>MESH <span class="pulse" aria-hidden="true">☠</span>'
def test_home_uses_the_app_header_logo_markup():
    page = ds.load_page()
    assert f'<h1 class="logo">{LOGO}</h1>' in page
    assert f'<p class="hm-brand logo">{LOGO}</p>' in view_home()
    assert "hm-word" not in page
def test_the_logo_has_one_css_rule_and_the_home_bar_only_resizes_it():
    styles = css()
    assert re.search(r"\.logo \{[^}]*letter-spacing: \.08em", styles)
    assert re.search(r"\.logo span \{[^}]*color: var\(--ghost\)", styles)
    assert re.search(r"\.hm-brand \{[^}]*font-size:", styles)
def test_the_ghost_mascot_stays_everywhere_else():
    page = ds.load_page()
    brand = re.search(r'<p class="hm-brand logo">.*?</p>', page, re.S).group(0)
    assert "#ghost" not in brand
    assert re.search(r'<div class="tour-head"><svg class="ghost-mini"', page)
    assert '<strong><svg class="ghost-mini" aria-hidden="true" focusable="false"><use href="#ghost"/></svg>Demo mode</strong>' in page
    assert page.count('<use href="#ghost"/>') >= 5
