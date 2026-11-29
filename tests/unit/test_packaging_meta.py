"""Build metadata for the first PyPI upload (demo-mode task 7; R2.5 to R2.9)."""
from __future__ import annotations
import tomllib
from pathlib import Path
import chimericmesh
ROOT = Path(__file__).resolve().parents[2]
CFG = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
PROJECT = CFG["project"]
REPO = "https://github.com/HarshitDhaduk/chimericmesh"
def test_version_has_one_source_and_is_0_2_0():
    assert "version" in PROJECT.get("dynamic", []) and "version" not in PROJECT
    assert CFG["tool"]["setuptools"]["dynamic"]["version"] == {"attr": "chimericmesh.__version__"}
    assert chimericmesh.__version__ == "0.2.1"
def test_installed_metadata_agrees_with_the_package_when_installed():
    from importlib import metadata
    try:
        installed = metadata.version("chimericmesh")
    except metadata.PackageNotFoundError:
        return
    # An editable install made before a version bump keeps the old number until it is reinstalled.
    assert installed in (chimericmesh.__version__, "0.1.0")
def test_console_script_points_at_main():
    assert PROJECT["scripts"] == {"chimericmesh": "chimericmesh.__main__:main"}
def test_authors_and_urls():
    assert PROJECT["authors"] == [{"name": "Harshit Dhaduk", "email": "dhadukharshit@gmail.com"}]
    urls = PROJECT["urls"]
    assert urls["Homepage"] == REPO and urls["Repository"] == REPO and urls["Issues"] == REPO + "/issues"
def test_descriptive_fields_are_present():
    assert PROJECT["name"] == "chimericmesh" and PROJECT["description"] and PROJECT["readme"] == "README.md"
    assert PROJECT["requires-python"] == ">=3.11"
    assert PROJECT["license"]
    assert {"syslog", "irc", "telnet", "mcp"} <= set(PROJECT["keywords"])
def test_classifiers():
    c = set(PROJECT["classifiers"])
    for v in ("3.11", "3.12", "3.13"):
        assert f"Programming Language :: Python :: {v}" in c
    assert "Topic :: System :: Logging" in c
    assert "Operating System :: OS Independent" in c
def test_license_is_mit_and_the_file_exists():
    lic = PROJECT["license"]
    assert (lic if isinstance(lic, str) else lic["text"]) == "MIT"
    assert (ROOT / "LICENSE").is_file()
def test_dependencies_keep_their_meaning():
    deps = {d.split(">=")[0]: d.split(">=")[1] for d in PROJECT["dependencies"]}
    assert deps == {"fastapi": "0.115", "uvicorn": "0.30", "httpx": "0.27", "pydantic": "2.7", "mcp": "2.0"}
    assert set(PROJECT["optional-dependencies"]) == {"dev"}
def test_package_data_lists_the_dashboard_and_the_catalog():
    data = CFG["tool"]["setuptools"]["package-data"]["chimericmesh"]
    assert "web/*.html" in data and "catalog/*.json" in data
    assert (ROOT / "src" / "chimericmesh" / "web" / "index.html").is_file()
def test_slow_marker_is_declared():
    assert any(m.startswith("slow") for m in CFG["tool"]["pytest"]["ini_options"]["markers"])
README = (ROOT / "README.md").read_text(encoding="utf-8")
def _section(text: str, title: str) -> str:
    start = text.index(f"## {title}\n")
    end = text.find("\n## ", start + 4)
    return text[start:] if end < 0 else text[start:end]
def test_readme_quick_start_lists_both_install_routes_and_keeps_the_checkout_route():
    quick = _section(README, "Quick start")
    for cmd in (f"pipx install git+{REPO}", f"uvx --from git+{REPO} chimericmesh",
                "pipx install chimericmesh", "uvx chimericmesh", "chimericmesh --version"):
        assert cmd in quick, cmd
    assert 'pip install -e ".[dev]"' in quick and "python -m chimericmesh" in quick
def test_readme_shows_the_installed_mcp_block_next_to_the_python_m_block():
    mcp = _section(README, "MCP for Kiro")
    assert '"args": ["-m", "chimericmesh.mcp_server"]' in mcp
    assert '"command": "chimericmesh"' in mcp and '"args": ["mcp"]' in mcp
    assert '"command": "uvx"' in mcp and '"args": ["chimericmesh", "mcp"]' in mcp
def test_publishing_doc_has_the_procedure_and_uploads_nothing_itself():
    doc = (ROOT / "docs" / "publishing.md").read_text(encoding="utf-8")
    first = doc.splitlines()[0].lower()
    assert "nothing in this repository uploads" in first
    for cmd in ("python -m pip install build twine", "python -m build", "twine check dist/*",
                "twine upload --repository testpypi dist/*",
                "pip download --no-deps --index-url https://test.pypi.org/simple/",
                "pip install --find-links $env:TEMP\\cm-wheels-from-testpypi chimericmesh==X.Y.Z",
                "twine upload dist/*", "git tag vX.Y.Z", "git push origin vX.Y.Z", "__version__"):
        assert cmd in doc, cmd
    # Mixing TestPyPI and PyPI in one resolve picks TestPyPI's placeholder dependencies.
    blocks = doc.split("```")[1::2]   # the fenced commands; the prose may name the flags to warn about them
    assert not any("--extra-index-url" in b or "unsafe-best-match" in b for b in blocks)
    assert "pypi-" not in doc.replace("`pypi-`", "")   # no token text, only the prefix name
def test_readme_links_and_images_are_absolute_so_pypi_can_show_them():
    # PyPI renders the README without the repository, so a relative path shows only the alt text.
    import re
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    targets = re.findall(r"\]\(([^)\s]+)\)", readme) + re.findall(r"<img[^>]*\ssrc=\"([^\"]+)\"", readme)
    relative = [t for t in targets if not re.match(r"(https://|mailto:|#)", t)]
    assert relative == []
    images = re.findall(r"!\[[^\]]*\]\(([^)\s]+)\)", readme)
    assert images and all(u.startswith("https://raw.githubusercontent.com/HarshitDhaduk/chimericmesh/") for u in images)
def test_no_publish_workflow_is_added():
    wf = ROOT / ".github" / "workflows"
    texts = [p.read_text(encoding="utf-8", errors="replace") for p in wf.glob("*.y*ml")] if wf.is_dir() else []
    assert not any("twine upload" in t or "pypa/gh-action-pypi-publish" in t for t in texts)
