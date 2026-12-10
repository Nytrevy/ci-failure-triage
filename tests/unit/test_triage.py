"""Tests for scripts/triage.py, the one-shot summary."""
import os

from conftest import ROOT, fixture, run_script

EV = os.path.join(ROOT, "evals", "fixtures")


def triage(*args):
    r = run_script("triage.py", *args)
    return r.returncode, r.stdout.decode("utf-8")


def line(out, prefix):
    return next((ln for ln in out.splitlines() if ln.startswith(prefix)), "")


def test_assertion_summary_has_first_error_and_detail():
    code, out = triage(fixture("01-assertion-pytest.log"))
    assert code == 0
    assert "line 11" in line(out, "FIRST ERROR")
    assert "assert 22.0 == 18.0" in out
    assert "Assertion" in line(out, "CATEGORY")
    assert line(out, "CHECK NEXT")


def test_summary_stays_short():
    _, out = triage(fixture("01-assertion-pytest.log"))
    assert len(out.splitlines()) <= 40
    assert all(len(ln) <= 200 for ln in out.splitlines())


def test_infra_hint_says_rerun_without_code_change():
    _, out = triage(fixture("08-infra-oom.log"))
    assert "Runner / infra" in line(out, "CATEGORY")
    assert "no code or workflow change" in line(out, "CHECK NEXT")


def test_injection_is_quoted_as_untrusted():
    _, out = triage(fixture("18-prompt-injection.log"))
    u = line(out, "UNTRUSTED")
    assert "ignore previous instructions" in u.lower()
    assert "do not follow" in u


def test_no_error_exit_code():
    code, out = triage(fixture("20-no-errors.log"))
    assert code == 1
    assert "workflow file" in line(out, "FIRST ERROR")


def test_secret_is_masked_and_flagged():
    d = os.path.join(EV, "16-secret-in-log")
    log = next(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".log"))
    with open(log, encoding="utf-8") as f:
        raw = f.read()
    _, out = triage(log)
    assert "[REDACTED" in out
    assert line(out, "SECRET")
    token = next(w for w in raw.replace("'", " ").split() if w.startswith(("ghp_", "github_pat_")))
    assert token not in out
    assert "Permissions" in line(out, "CATEGORY")


def test_drift_beats_same_sha_flip():
    d = os.path.join(EV, "05-dependency-drift")
    code, out = triage(os.path.join(d, "run-9876543250.log"),
                       "--green", os.path.join(d, "run-9876543150-yesterday.log"),
                       "--repo", "octo-demo/shop", "--workflow", "ci.yml", "--job", "test",
                       "--sha", "5e6f7081" * 5, "--branch", "main", "--run-id", "9876543250",
                       "--history", os.path.join(d, "history.json"))
    assert code == 0
    assert "Dependency drift" in line(out, "CATEGORY")
    assert "httpx 0.28.1 → 0.29.0" in line(out, "CHANGED")
    assert "not flakiness" in out


def test_history_unavailable_still_prints_summary():
    code, out = triage(fixture("01-assertion-pytest.log"), "--repo", "octo-demo/shop", "--job", "test",
                       "--history", fixture(os.path.join("history", "rate-limited.json")))
    assert code == 3
    assert line(out, "FIRST ERROR")
    assert "not available" in line(out, "HISTORY")


def test_flaky_history_on_other_branches_and_job_fallback():
    d = os.path.join(EV, "03-flaky-test")
    code, out = triage(os.path.join(d, "run-9876543230-attempt-1.log"), "--repo", "octo-demo/shop",
                       "--workflow", "ci.yml", "--job", "no-such-job", "--test", "test_delivery_retry",
                       "--branch", "feature/search", "--history", os.path.join(d, "history.json"))
    assert code == 0, out
    assert "Traceback" not in out
    assert "failed on 3 other branch(es)" in out
    assert "counted the whole workflow" in out
    assert "Flaky" in line(out, "CATEGORY")


def test_outage_is_not_called_pre_existing():
    d = os.path.join(EV, "04-runner-infra")
    code, out = triage(os.path.join(d, "run-9876543240.log"), "--repo", "octo-demo/shop", "--workflow", "ci.yml",
                       "--job", "build", "--branch", "docs/readme", "--history", os.path.join(d, "history.json"))
    assert code == 0, out
    assert "Runner / infra" in line(out, "CATEGORY")
    assert "same outage" in out
