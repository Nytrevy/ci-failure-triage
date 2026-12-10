import json
import os
import sys

import pytest

import flaky_check as fc
from conftest import fixture, run_script

SHA = "1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b"
NOW = "2026-12-10T00:00:00Z"


def check(hist, *extra):
    args = ["--repo", "octo-demo/shop", "--workflow", "ci.yml", "--fixture", fixture(f"history/{hist}"),
            "--now", NOW, *extra]
    r = run_script("flaky_check.py", *args)
    return r.returncode, json.loads(r.stdout)


def test_help():
    r = run_script("flaky_check.py", "--help")
    assert r.returncode == 0 and b"--sha" in r.stdout


def test_same_sha_rerun_detected():
    code, out = check("same-sha-flip.json", "--job", "integration", "--sha", SHA[:7], "--branch", "feature/cart")
    assert code == 0
    assert out["verdict"] == "flaky" and out["confidence"] == "High"
    assert out["current_sha"]["results"] == ["failure", "success"]


def test_unrelated_branches_flaky_or_preexisting():
    code, out = check("other-branches.json", "--job", "integration", "--sha", SHA, "--branch", "feature/cart",
                      "--test", "test_delivery_retry")
    assert out["verdict"] == "flaky-or-pre-existing"
    assert out["confidence"] == "High"
    assert out["test_level"]["checked_jobs"] == 3
    assert len(out["failing_other_branches"]) == 3


def test_pre_existing_on_default_branch():
    code, out = check("pre-existing.json", "--job", "test", "--sha", SHA, "--branch", "feature/cart")
    assert out["verdict"] == "pre-existing"
    assert out["default_branch_health"]["failing_streak"] == 2
    assert out["default_branch_health"]["first_bad_sha"] == "c2" * 20
    assert out["default_branch_health"]["last_green_sha"] == "c3" * 20


def test_likely_real():
    code, out = check("likely-real.json", "--job", "test", "--sha", SHA, "--branch", "feature/cart")
    assert code == 0 and out["verdict"] == "likely-real"


def test_single_matrix_cell_not_flaky():
    code, out = check("matrix.json", "--job", "test (windows-latest, 3.13)", "--run-id", "501",
                      "--branch", "feature/cart", "--sha", SHA)
    assert out["verdict"] == "likely-real"
    assert out["matrix"]["failed_cells"] == ["test (windows-latest, 3.13)"]
    assert len(out["matrix"]["passed_cells"]) == 3


def test_empty_history():
    code, out = check("empty.json", "--job", "test")
    assert code == 1
    assert out["verdict"] == "insufficient-history"


def test_rate_limit():
    code, out = check("rate-limited.json", "--job", "test")
    assert code == 3
    assert out["error"] == "rate_limited"


def test_gh_missing():
    r = run_script("flaky_check.py", "--repo", "o/r", "--gh", "definitely-not-gh-xyz")
    assert r.returncode == 4
    assert json.loads(r.stdout)["error"] == "gh_missing"


def test_bad_repo_usage():
    assert run_script("flaky_check.py", "--repo", "noslash").returncode == 2


def test_live_gh_errors_are_classified(tmp_path, monkeypatch):
    """A fake gh that fails like a rate-limited API call."""
    if sys.platform.startswith("win"):
        pytest.skip("shell shim test runs on POSIX")
    gh = tmp_path / "gh"
    gh.write_text("#!/bin/sh\necho 'gh: API rate limit exceeded for user ID 1.' >&2\nexit 1\n")
    os.chmod(gh, 0o755)
    api = fc.GhApi(str(gh))
    with pytest.raises(fc.ApiError) as e:
        api.get("repos/o/r")
    assert e.value.kind == "rate_limited"
