"""The docs describe the demo mode as built (demo-mode task 18; R2.8, R2.9, R8.2)."""
from __future__ import annotations
import re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text(encoding="utf-8")
DOCS = {n: (ROOT / "docs" / n).read_text(encoding="utf-8")
        for n in ("demo-script.md", "devpost-description.md", "kiro-usage.md", "publishing.md")}
def _install_block() -> list[str]:
    start = README.index("### Install\n")
    end = README.index("\n### ", start + 5)
    cmds: list[str] = []
    for block in re.findall(r"```powershell\n(.*?)```", README[start:end], re.S):
        for line in block.splitlines():
            cmd = line.split("#", 1)[0].strip()
            if cmd:
                cmds.append(re.sub(r"\s+", " ", cmd))
    return cmds
def test_every_command_in_the_install_block_is_in_the_publishing_doc():
    cmds = _install_block()
    assert len(cmds) >= 7
    publishing = re.sub(r"\s+", " ", DOCS["publishing.md"])
    for cmd in cmds:
        assert cmd in publishing, cmd
def test_readme_documents_the_demo_and_mute():
    assert "chimericmesh demo" in README and "Try the demo" in README and "Show tour" in README
    assert "Exit demo" in README and "Mute a service" in README and "PUT /api/services/{id}/mute" in README
    assert "demo is not installed" not in README
def test_no_doc_claims_a_demo_time_limit_or_the_old_home():
    for name, text in {"README.md": README, **DOCS}.items():
        assert not re.search(r"30[- ]minute demo|demo (expires|ends) after", text, re.I), name
def test_the_demo_script_opens_on_home_and_keeps_the_judge_tips():
    s = DOCS["demo-script.md"]
    assert "Try the demo" in s and "Home" in s and "chimericmesh demo" in s
    for tip in ("first 10 to 15 seconds", "Never type live", "spec, a hook and the steering file"):
        assert tip in s, tip
def test_kiro_usage_lists_the_demo_mode_spec_and_it_exists():
    assert (ROOT / ".kiro" / "specs" / "demo-mode" / "tasks.md").is_file()
    assert "demo-mode" in DOCS["kiro-usage.md"]
    assert "nine folders" in DOCS["kiro-usage.md"] and "eight folders" not in DOCS["kiro-usage.md"]
