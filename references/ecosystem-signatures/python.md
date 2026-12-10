# Python: pytest, ruff, mypy, pip, poetry, uv

## pytest

| Log text | Meaning | Category |
|---|---|---|
| `tests/x.py::test_y FAILED` (progress line) | first failing test, in execution order | 1 |
| `_____ test_y _____` then `E   assert …` | failure detail; the `E` lines are the assertion | 1 |
| `FAILED tests/x.py::test_y - …` in "short test summary info" | summary at the end; **not** the first error | 15 |
| `ERROR collecting tests/x.py` / `Interrupted: N errors during collection` | import failed before any test ran | 5 or 6 |
| `E   ModuleNotFoundError: No module named 'pkg'` | missing dependency or wrong package layout | 5 (or 6/7) |
| `E   ImportError: cannot import name 'X' from 'pkg'` right after a new version installs | upstream API change | 6 |
| `RERUN` (pytest-rerunfailures), `flaky` plugin output | test already known to be flaky | 2 |
| `Timeout >300.0s` (pytest-timeout) | hang; check for deadlock, network, or infra | 2 / 8 |
| `Fatal Python error: Segmentation fault` | C-extension crash; check wheel versions | 6 / 12 |
| `PermissionError: [WinError 32]` | file still open on Windows | 12 |
| `UnicodeEncodeError: 'charmap'` | Windows console encoding; set `PYTHONIOENCODING=utf-8` or `encoding="utf-8"` | 12 |

Order: the first `FAILED` progress line (with `-v`) or the first `____ test ____`
section is the first failure. Look for `conftest.py` fixtures shared between failing tests
before blaming each test.

Useful checks: `pytest -p no:randomly` vs random order (ordering flakes);
`pytest --lf` locally; `python -c "import pkg; print(pkg.__version__)"` versions.

## ruff / flake8 / black

| Log text | Category |
|---|---|
| `src/a.py:3:1: F401 [*] 'os' imported but unused` | 3 |
| `Found 2 errors.` / `[*] 1 fixable with the --fix option` | 3 (summary) |
| `Would reformat: src/a.py` / `1 file would be reformatted` | 3 (format) |

Same code green yesterday? Check whether ruff/black is unpinned (`pip install ruff`
without a version): a new release adds rules (category 6). Fix by pinning the version
in the workflow or `pyproject.toml`, or by fixing the new findings.

## mypy / pyright

| Log text | Category |
|---|---|
| `src/a.py:12: error: Argument 1 to "f" has incompatible type "str"; expected "int"  [arg-type]` | 4 |
| `Found 3 errors in 2 files (checked 40 source files)` | 4 (summary) |
| `error: Library stubs not installed for "requests"` | 6 / 7 |
| pyright `error: … (reportOptionalMemberAccess)` | 4 |

New stubs (`types-*`) or a new mypy version can add errors on unchanged code: compare
installed versions with the last green run.

## pip / poetry / uv

| Log text | Category |
|---|---|
| `ERROR: Could not find a version that satisfies the requirement x==1.2` / `No matching distribution found` | 6 (yanked/removed version, or Python version too new/old) |
| `ResolutionImpossible` / `pip's dependency resolver … conflicts` | 6 |
| `Successfully installed pkg-2.0.0` while last green run had `pkg-1.9` | 6 (drift; cite both lines) |
| `pyproject.toml changed significantly since poetry.lock was last generated` | 7 |
| `The lockfile at uv.lock needs to be updated, but --locked was provided` | 7 |
| `error: externally-managed-environment` | 12 (runner image changed) |
| `ReadTimeoutError`, `HTTP error 503` from pypi | 8 |

Fixes: `pip install "pkg<2"` or a constraints file; `poetry lock --no-update`; `uv lock`.
Prefer committing a lockfile when the project has none.
