"""Property 4 (demo-mode task 13.1): ``build_env`` never copies a name outside the allow-list."""
from __future__ import annotations
from hypothesis import given, settings, strategies as st
from chimericmesh.demo.env import ALLOWED_NAMES, FIXED_NAMES, build_env
from chimericmesh.demo.ports import DemoPorts
PORTS = DemoPorts(41001, 41002, 41003, 41004, 41005)
names = st.one_of(
    st.text(max_size=20),
    st.sampled_from(["CHIMERICMESH_DB", "CHIMERICMESH_WEBHOOK_URL", "CHIMERICMESH_TOKEN_FILE", "PYTHONPATH", "HOME", "path",
                     "CHIMERICMESH_X", "PATH", "TEMP", "USERPROFILE", "chimericmesh_home"]),
    st.text(alphabet="CHIMERICMESH_abcdef", max_size=24).map(lambda s: "CHIMERICMESH_" + s),
)
values = st.text(max_size=30).filter(lambda s: "\x00" not in s)
@settings(max_examples=200, deadline=None)
@given(parent=st.dictionaries(names, values, max_size=15), ci=st.booleans())
def test_property_4_only_allowed_and_fixed_names(parent, ci):
    env = build_env(parent, "HOMEDIR", PORTS, case_insensitive=ci, package_file="/x/src/chimericmesh/__init__.py")
    permitted = set(ALLOWED_NAMES) | set(FIXED_NAMES) | {"PYTHONPATH"}
    assert set(env) <= permitted
    chim = {k: v for k, v in env.items() if k.startswith("CHIMERICMESH_")}
    assert set(chim) <= set(FIXED_NAMES)
    fixed_reference = build_env({}, "HOMEDIR", PORTS, case_insensitive=ci, package_file="/x/src/chimericmesh/__init__.py")
    for key in FIXED_NAMES:
        assert env[key] == fixed_reference[key]
    assert env["PYTHONPATH"] == fixed_reference["PYTHONPATH"]
    for key, value in env.items():
        if key in ALLOWED_NAMES and key not in FIXED_NAMES:
            assert value in parent.values()
