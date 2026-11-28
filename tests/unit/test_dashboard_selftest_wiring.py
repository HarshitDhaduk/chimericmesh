"""The in-page self-test (#selftest) can only call functions listed in runSelfTest's `fns` map.

A case for a function missing from the map fails in the browser with "fns[c.name] is not a function" while every
Python test stays green (the cases are only counted here). This pins the map to the cases.
"""
from __future__ import annotations
import re
import dashboard_static as ds
from test_dashboard_core import case_names
def wired() -> set[str]:
    body = ds.strip_comments(ds.functions(ds.script_text())["runSelfTest"])
    m = re.search(r"const fns = \{(.*?)\};", body, re.S)
    assert m
    return {n.strip() for n in m.group(1).split(",") if n.strip()}
def test_every_selftest_case_names_a_wired_function():
    missing = set(case_names()) - wired()
    assert not missing, sorted(missing)
