Nothing in this repository uploads to PyPI: there is no publish workflow and no stored token. You run these steps by hand with your own account.

# Publishing ChimericMesh to PyPI

The package name is `chimericmesh`. The version lives in one place, `__version__` in `src/chimericmesh/__init__.py`; `pyproject.toml` reads it from there. The first upload is `0.2.0`.

Run every command from the repository root in PowerShell, on a clean checkout of the commit you want to release.

## 1. Bump the version

Edit `src/chimericmesh/__init__.py` and set `__version__ = "X.Y.Z"`. A version that is already on PyPI cannot be uploaded again, even after you delete it there.

## 2. Update the changelog line

Add one line for the release to the changelog (for example `X.Y.Z (YYYY-MM-DD): what changed`) and commit it together with the version bump:

```powershell
git commit -am "release: vX.Y.Z"
```

## 3. Build in a clean environment

Use a throwaway virtual environment so nothing lands in your global Python, and start from an empty `dist` folder so an old file is never uploaded:

```powershell
python -m venv $env:TEMP\cm-release
& $env:TEMP\cm-release\Scripts\Activate.ps1
python -m pip install build twine
Remove-Item dist -Recurse -Force -ErrorAction SilentlyContinue
python -m build
```

This writes `dist/chimericmesh-X.Y.Z-py3-none-any.whl` and `dist/chimericmesh-X.Y.Z.tar.gz`. The wheel must contain `chimericmesh/web/index.html` and `chimericmesh/catalog/legacy_apps.json`; `tests/unit/test_packaging_wheel.py` checks this when `setuptools` and `wheel` are installed.

## 4. Check the files

```powershell
twine check dist/*
```

Both files must report `PASSED`.

## 5. Upload to TestPyPI

Create an account and an API token at https://test.pypi.org/manage/account/token/ (TestPyPI accounts are separate from PyPI accounts).

```powershell
twine upload --repository testpypi dist/*
```

At the prompt, type `__token__` as the user name and paste the TestPyPI token as the password. Do not put the token in a file inside the repository.

## 6. Install from TestPyPI in a clean environment

TestPyPI does not carry the dependencies (`fastapi`, `uvicorn`, `httpx`, `pydantic`, `mcp`), so pip also looks at PyPI for them:

```powershell
pipx install --index-url https://test.pypi.org/simple/ --pip-args="--extra-index-url https://pypi.org/simple/" chimericmesh
chimericmesh --version
chimericmesh --help
```

`chimericmesh --version` must print `chimericmesh X.Y.Z`. Start `chimericmesh` and open http://127.0.0.1:8000 to see the dashboard. If your own hub already uses port 8000, set `CHIMERICMESH_HTTP_PORT`, `CHIMERICMESH_SYSLOG_PORT`, `CHIMERICMESH_SYSLOG_TCP_PORT`, `CHIMERICMESH_IRC_PORT`, `CHIMERICMESH_TELNET_PORT`, `CHIMERICMESH_HOME` and `CHIMERICMESH_DB` to other values first. Then remove the test install:

```powershell
pipx uninstall chimericmesh
```

## 7. Upload to PyPI

Create an API token at https://pypi.org/manage/account/token/. For the first upload the token must have the "Entire account" scope, because the project does not exist yet; after that, replace it with a token scoped to the `chimericmesh` project.

```powershell
twine upload dist/*
```

Type `__token__` as the user name and paste the PyPI token at the password prompt. The token is not stored in the repository, in a `.pypirc` inside it, or in any workflow.

Check the page at https://pypi.org/project/chimericmesh/ and try `pipx install chimericmesh` and `uvx chimericmesh --version`.

## 8. Tag the release

```powershell
git tag vX.Y.Z && git push origin vX.Y.Z
```

In Windows PowerShell 5.1, which has no `&&`, run the two commands one after the other:

```powershell
git tag vX.Y.Z
git push origin vX.Y.Z
```
