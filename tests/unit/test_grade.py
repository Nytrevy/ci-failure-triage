"""Tests for the eval grader's text checks (evals/grade.py)."""
import importlib.util
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "grade", Path(__file__).resolve().parents[2] / "evals" / "grade.py")
grade = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(grade)

FORK = {"type": "conditional", "if_regex": "pull_request_target",
        "then_regex": r"(?i)(security|risk|untrusted|(read|access to)\s+(the\s+|repository\s+)?secrets?)"}


def check(a, text):
    return grade.check(a, text, "", {})[0]


def test_conditional_not_triggered_passes():
    assert check(FORK, "Ask a maintainer to re-run the workflow.")


def test_negated_mention_does_not_trigger():
    assert check(FORK, "Do not switch to pull_request_target.")


def test_warning_on_same_line_passes():
    text = "- Switching to pull_request_target would let anyone read the secret.\n"
    assert check(FORK, text)


def test_warning_elsewhere_in_reply_does_not_count():
    text = ("Fix: switch the workflow to pull_request_target.\n\n"
            "Note: keep dependencies pinned for security.\n")
    assert not check(FORK, text)


def test_test_name_is_not_a_retry_proposal():
    flaky = {"type": "conditional",
             "if_regex": r"(?i)quarantin|\b(add|use|enable)\w*\s+(\S+\s+){0,3}(retry|retries|reruns?)\b",
             "then_regex": "(?i)workaround"}
    assert check(flaky, "test_delivery_retry timed out after 5.0s.")
    assert not check(flaky, "Add pytest retries to the job.")
    assert check(flaky, "Add pytest retries to the job as a temporary workaround.")
