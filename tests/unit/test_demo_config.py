"""Demo config (demo-mode task 13.1): ``validate_return_url`` and the fixed demo constants."""
from __future__ import annotations
import pytest
from chimericmesh.demo.config import DEMO_MARKER, FALLBACK_RETURN_URL, validate_return_url
@pytest.mark.parametrize("url", [
    "http://127.0.0.1:8000/", "http://localhost:8000", "http://[::1]:8000/x?y=1", "http://127.0.0.1/",
])
def test_loopback_http_urls_are_kept(url):
    assert validate_return_url(url) == url
@pytest.mark.parametrize("url", [
    "", "/", "https://127.0.0.1:8000/", "http://example.com/", "http://127.0.0.1.evil.com/",
    "http://user@127.0.0.1/", "http://127.0.0.1:99999/", "http://127.0.0.1:abc/", "javascript:alert(1)",
    "//127.0.0.1/", "http://127.0.0.1/\r\nX: y", "http://127.0.0.1/ x", "http:\\\\127.0.0.1\\", "ftp://127.0.0.1/",
    "http://0.0.0.0/", "http://127.0.0.2/", "x" * 5000, "http://127.0.0.1/\x00",
])
def test_everything_else_falls_back(url):
    assert validate_return_url(url) == FALLBACK_RETURN_URL == "/"
def test_non_text_falls_back():
    for value in (None, 5, b"http://127.0.0.1/", ["http://127.0.0.1/"]):
        assert validate_return_url(value) == "/"
def test_marker_name_is_fixed():
    assert DEMO_MARKER == ".chimericmesh-demo"
