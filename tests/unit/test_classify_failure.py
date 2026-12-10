import json

import pytest

import classify_failure as cf
from conftest import fixture, run_script


def classify_file(name, *flags):
    r = run_script("classify_failure.py", fixture(name), *flags)
    return r.returncode, json.loads(r.stdout)


def via_extract(name, *flags):
    ex = run_script("extract_errors.py", fixture(name)).stdout.decode()
    r = run_script("classify_failure.py", "-", *flags, stdin=ex)
    return json.loads(r.stdout)


# One case per taxonomy category (15). Flags stand in for evidence that a
# single log cannot show (history, default branch, matrix, position).
@pytest.mark.parametrize("log,flags,expected", [
    ("01-assertion-pytest.log", [], "assertion"),
    ("02-flaky-rerun.log", ["--flaky-evidence"], "flaky"),
    ("03-lint-ruff.log", [], "lint"),
    ("04-typecheck-tsc.log", [], "typecheck"),
    ("05-build-rust.log", [], "build"),
    ("06-dependency-drift-pip.log", [], "dependency-drift"),
    ("07-lockfile-pnpm.log", [], "lockfile-cache"),
    ("08-infra-oom.log", [], "infra"),
    ("09-permissions-fork.log", [], "permissions-secrets"),
    ("10-workflow-yaml.log", [], "workflow-yaml"),
    ("11-action-deprecation.log", [], "action-deprecation"),
    ("12-matrix-windows.log", [], "matrix-specific"),
    ("13-container-registry.log", [], "container-registry"),
    ("14-pre-existing-go.log", ["--default-branch-failing"], "pre-existing"),
    ("15-cascade-missing-import.log", [], "build"),
])
def test_each_category(log, flags, expected):
    code, out = classify_file(log, *flags)
    assert code == 0
    assert out["category"] == expected, out


def test_cascade_category_for_summary_line():
    out = cf.classify("make[2]: *** [Makefile:12: all] Error 2", {})
    assert out["category"] == "cascade"


def test_cascade_flag():
    out = cf.classify("E   assert 1 == 2", {"cascade": "secondary"})
    assert out["category"] == "cascade"


def test_flaky_text_signature_alone():
    out = cf.classify("tests/test_x.py::test_a RERUN\ntests/test_x.py::test_a PASSED", {})
    assert out["category"] == "flaky"


def test_registry_503_is_infra():
    assert via_extract("19-registry-503.log")["category"] == "infra"


def test_extract_json_input():
    assert via_extract("05-build-rust.log")["category"] == "build"


def test_ambiguous_is_low():
    # an assertion-style line and a registry-auth line with similar weight
    text = "AssertionError: upload failed\nunauthorized: authentication required"
    out = cf.classify(text, {})
    assert out["confidence"] == "Low"


def test_clear_signal_is_high():
    assert cf.classify("No space left on device", {})["confidence"] == "High"


def test_unknown_input():
    r = run_script("classify_failure.py", "-", stdin="everything is fine here\n")
    assert r.returncode == 1
    assert json.loads(r.stdout)["category"] == "unknown"


def test_help():
    r = run_script("classify_failure.py", "--help")
    assert r.returncode == 0 and b"--flaky-evidence" in r.stdout


def test_bad_path_exit_2():
    assert run_script("classify_failure.py", "nope/nope.txt").returncode == 2


def test_fifteen_categories_documented():
    assert [c[0] for c in cf.CATEGORIES] == list(range(1, 16))
