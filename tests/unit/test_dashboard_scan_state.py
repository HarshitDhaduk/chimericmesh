"""F4 (demo-mode R1.5, R1.6): the Discovery waiting state and an honest empty result."""
from __future__ import annotations
import json
import re
from pathlib import Path
import dashboard_static as ds
from test_dashboard_ux import code, css, run_pure
CATALOG = Path(__file__).resolve().parents[2] / "src" / "chimericmesh" / "catalog" / "legacy_apps.json"
def test_empty_text_says_what_was_looked_at_and_why_nothing_matched():
    t = run_pure("emptyScanText({processes_seen: 212, listeners_seen: 17})")
    assert t == ("Looked at 212 processes and 17 listening ports. Nothing matched the 15 known apps. "
                 "A Python script or a custom daemon is not one of them.")
def test_empty_text_uses_singular_nouns_for_one():
    t = run_pure("emptyScanText({processes_seen: 1, listeners_seen: 1})")
    assert t.startswith("Looked at 1 process and 1 listening port. ")
def test_empty_text_without_counts_does_not_invent_them():
    for arg in ("{}", "null", "{processes_seen: 'x', listeners_seen: null}", "{processes_seen: -3, listeners_seen: 2.5}"):
        t = run_pure(f"emptyScanText({arg})")
        assert t == "Nothing matched the 15 known apps. A Python script or a custom daemon is not one of them.", arg
def test_a_limited_scan_says_so_instead_of_claiming_zero_processes_were_seen():
    t = run_pure("emptyScanText({processes_seen: 0, listeners_seen: 93, limited: true, reason: 'tools failed: tasklist'})")
    assert t.startswith("Looked at 0 processes and 93 listening ports. Nothing matched")
    assert t.endswith("The scan was limited (tools failed: tasklist), so it may have missed apps.")
    assert "limited" not in run_pure("emptyScanText({processes_seen: 5, listeners_seen: 2, limited: true, reason: ''})")
    assert "limited" not in run_pure("emptyScanText({processes_seen: 5, listeners_seen: 2, limited: false, reason: 'x'})")
    long = run_pure("emptyScanText({processes_seen: 5, listeners_seen: 2, limited: true, reason: 'y'.repeat(500)})")
    assert len(long) < 400
def test_the_known_app_count_in_the_text_is_the_catalog_size():
    n = len(json.loads(CATALOG.read_text(encoding="utf-8"))["apps"])
    assert run_pure("KNOWN_APPS_COUNT") == n == 15
def test_scan_state_text_has_one_constant_running_sentence():
    assert run_pure("scanStateText('running')") == "Scanning this machine..."
    assert run_pure("[scanStateText('starting'), scanStateText('stalled'), scanStateText('expired'), scanStateText('done'), scanStateText('x'), scanStateText(null)]") == [
        "Starting scan...", "The scan is taking too long. Check again.", "The scan expired. Run it again.", "", "", ""]
def media_blocks(text: str, query: str) -> list[tuple[int, int]]:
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
def test_every_keyframes_animation_is_used_only_when_motion_is_allowed():
    c = css()
    names = re.findall(r"@keyframes\s+([\w-]+)", c)
    assert {"pulse", "sweep"} <= set(names)
    spans = media_blocks(c, "prefers-reduced-motion: no-preference")
    kf = [m.start() for m in re.finditer(r"@keyframes\s", c)]
    for m in re.finditer(r"animation(?:-name)?\s*:\s*([^;}]*)", c):
        inside = any(a < m.start() < b for a, b in spans)
        assert inside, f"animation outside the no-preference block: {m.group(0)}"
    for name in names:
        uses = [m.start() for m in re.finditer(rf"animation[^;}}]*\b{name}\b", c)]
        assert uses, f"keyframes {name} is never used"
    assert kf  # the check above ran over real rules
def test_scan_bar_is_a_static_partial_fill_without_motion_and_fits_a_phone():
    c = css()
    base = re.search(r"\.scan\s*\{([^}]*)\}", c).group(1)
    assert "max-width" in base and "overflow: hidden" in base
    bar = re.search(r"\.scan-bar\s*\{([^}]*)\}", c).group(1)
    assert "animation" not in bar and "width:" in bar
def test_markup_has_one_decorative_scan_bar_and_one_live_region():
    page = ds.load_page()
    m = re.search(r'<div id="discScan" class="scan"([^>]*)>\s*<div class="scan-bar"[^>]*></div>\s*</div>', page)
    assert m and "hidden" in m.group(1) and "aria-live" not in m.group(1)
    assert page.index('id="discScan"') < page.index('id="discStatus"')
    disc = page[page.index('id="view-discovery"'):page.index('id="view-rules"')]
    assert disc.count("aria-live") == 1 and 'id="discStatus" role="status" aria-live="polite"' in disc
def test_render_discovery_uses_the_pure_texts_and_a_constant_running_message():
    body = code("renderDiscovery")
    assert "scanStateText(sc.state)" in body and "emptyScanText(sc)" in body
    assert "$('discScan').hidden" in body
    assert "Math.floor((Date.now()" not in body          # no ticking counter: the live region says it once
    assert "Nothing visible is listening here" not in body
    dm = code("discMsg")
    assert "textContent === " in dm or "textContent !== " in dm   # an identical text is not written again
def test_empty_result_offers_the_two_actions():
    body = code("renderDiscovery")
    assert "'Add a service by hand'" in body and "'Try the demo'" in body
    assert "renderServiceForm(null)" in body and "startDemo()" in body  # task 16: the button starts the demo
    assert "innerHTML" not in body
