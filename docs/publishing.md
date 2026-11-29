Nothing in this repository uploads to PyPI: there is no publish workflow and no stored token. You run these steps by hand with your own account.

# Publishing ChimericMesh to PyPI

The package name is `chimericmesh`. The version lives in one place, `__version__` in `src/chimericmesh/__init__.py`; `pyproject.toml` reads it from there. The first PyPI upload is `0.2.2`; `0.2.0` and `0.2.1` exist only on TestPyPI, where its page showed the screenshots as plain text.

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

This writes `dist/chimericmesh-X.Y.Z-py3-none-any.whl` and `dist/chimericmesh-X.Y.Z.tar.gz`. The wheel must contain `chimericmesh/web/index.html`, `chimericmesh/catalog/legacy_apps.json`, `chimericmesh/catalog/demo_apps.json` and `chimericmesh/demo/apps/orders_api.py`; `tests/unit/test_packaging_wheel.py` checks this when `setuptools` and `wheel` are installed.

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

Take only `chimericmesh` from TestPyPI and every dependency (`fastapi`, `uvicorn`, `httpx`, `pydantic`, `mcp`) from PyPI. Do not mix the two indexes with `--extra-index-url` or `--index-strategy unsafe-best-match`: TestPyPI carries unrelated placeholder uploads under the same names (for example a broken `fastapi 1.0`), and pip or uv then picks those because their version number is higher.

```powershell
python -m venv $env:TEMP\cm-testpypi
$py = "$env:TEMP\cm-testpypi\Scripts\python.exe"
& $py -m pip download --no-deps --index-url https://test.pypi.org/simple/ --dest $env:TEMP\cm-wheels-from-testpypi chimericmesh==X.Y.Z
& $py -m pip install --find-links $env:TEMP\cm-wheels-from-testpypi chimericmesh==X.Y.Z
& $env:TEMP\cm-testpypi\Scripts\chimericmesh.exe --version
& $env:TEMP\cm-testpypi\Scripts\chimericmesh.exe --help
```

`chimericmesh --version` must print `chimericmesh X.Y.Z`. Start `& $env:TEMP\cm-testpypi\Scripts\chimericmesh.exe` and open http://127.0.0.1:8000 to see the dashboard. If your own hub already uses port 8000, set `CHIMERICMESH_HTTP_PORT`, `CHIMERICMESH_SYSLOG_PORT`, `CHIMERICMESH_SYSLOG_TCP_PORT`, `CHIMERICMESH_IRC_PORT`, `CHIMERICMESH_TELNET_PORT`, `CHIMERICMESH_HOME` and `CHIMERICMESH_DB` to other values first. Then remove the test install:

```powershell
Remove-Item $env:TEMP\cm-testpypi, $env:TEMP\cm-wheels-from-testpypi -Recurse -Force
```

## 7. Upload to PyPI

Create an API token at https://pypi.org/manage/account/token/. For the first upload the token must have the "Entire account" scope, because the project does not exist yet; after that, replace it with a token scoped to the `chimericmesh` project.

```powershell
twine upload dist/*
```

Type `__token__` as the user name and paste the PyPI token at the password prompt. The token is not stored in the repository, in a `.pypirc` inside it, or in any workflow.

Check the page at https://pypi.org/project/chimericmesh/ and try `pipx install chimericmesh` and `uvx chimericmesh --version`.

### Check every install route

The README "Install" block lists these commands. After a release, run each one in a clean shell (the GitHub routes work once the tag is pushed; the PyPI routes once step 7 is done) and look at the result. `tests/unit/test_packaging_meta.py` fails if a command in the README block is missing from this page.

```powershell
pipx install git+https://github.com/HarshitDhaduk/chimericmesh
uvx --from git+https://github.com/HarshitDhaduk/chimericmesh chimericmesh
pipx install chimericmesh
uvx chimericmesh
chimericmesh
chimericmesh --version
chimericmesh --help
```

`chimericmesh` starts the hub and stays in the foreground: stop it with Ctrl+C. Open http://127.0.0.1:8000, press **Try the demo** on Home, and check that the first incident shows up within about a minute and that **Exit demo** returns to Home. `chimericmesh demo` runs the same demo without the hub; it prints its address and stops on Ctrl+C. The demo uses free ports and a temporary folder, so it can run while your own hub is up.

## 8. Tag the release

```powershell
git tag vX.Y.Z && git push origin vX.Y.Z
```

In Windows PowerShell 5.1, which has no `&&`, run the two commands one after the other:

```powershell
git tag vX.Y.Z
git push origin vX.Y.Z
```
