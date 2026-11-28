"""Property 5 (demo-mode task 13.1): ``validate_return_url`` never raises and only accepts loopback http."""
from __future__ import annotations
from urllib.parse import urlsplit
from hypothesis import given, settings, strategies as st
from chimericmesh.demo.config import validate_return_url
candidates = st.one_of(
    st.text(max_size=80),
    st.builds(lambda host, port, tail: f"http://{host}{port}{tail}",
              st.sampled_from(["127.0.0.1", "localhost", "[::1]", "evil.com", "127.0.0.1.evil.com", "user@127.0.0.1", ""]),
              st.sampled_from(["", ":8000", ":0", ":99999", ":x"]),
              st.text(max_size=20)),
    st.none(), st.integers(), st.binary(max_size=20),
)
@settings(max_examples=400, deadline=None)
@given(candidates)
def test_property_5_loopback_http_or_fallback(value):
    out = validate_return_url(value)
    assert isinstance(out, str)
    if out == "/":
        return
    assert out == value
    parts = urlsplit(out)
    assert parts.scheme == "http"
    assert parts.hostname in {"127.0.0.1", "localhost", "::1"}
    assert parts.username is None and parts.password is None
    assert not any(ord(c) < 33 or ord(c) == 127 or c == "\\" for c in out)
