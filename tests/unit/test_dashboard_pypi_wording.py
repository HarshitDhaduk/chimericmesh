"""UI polish after 0.2.0: the PyPI install route is described in the present tense.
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
# ---- 5. PyPI wording ----------------------------------------------------------------------------------------
def test_the_pypi_heading_and_readme_say_it_in_the_present_tense():
    assert "<h3>From PyPI</h3>" in view_home()
    assert "once published" not in ds.load_page()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "once published" not in readme and "once the package is published" not in readme
    assert re.search(r"From PyPI:\n+```powershell\npipx install chimericmesh\n", readme)
