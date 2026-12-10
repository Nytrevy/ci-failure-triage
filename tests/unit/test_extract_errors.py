import io
import json
import time

import extract_errors as ee
from conftest import run_script


def extract_text(text, **kw):
    return ee.extract(io.StringIO(text), **kw)


def test_help_exits_zero():
    r = run_script("extract_errors.py", "--help")
    assert r.returncode == 0
    assert b"first causal error" in r.stdout


def test_missing_file_exit_2():
    r = run_script("extract_errors.py", "does/not/exist.log")
    assert r.returncode == 2


def test_strips_ansi(fx):
    r = run_script("extract_errors.py", fx("16-ansi-jest.log"))
    assert r.returncode == 0
    out = json.loads(r.stdout)
    assert "\x1b" not in json.dumps(out)
    assert out["first_error"]["text"] == "FAIL src/__tests__/price.test.ts"


def test_strips_timestamps_and_parses_job_step(fx):
    out = json.loads(run_script("extract_errors.py", fx("01-assertion-pytest.log")).stdout)
    fe = out["first_error"]
    assert fe["job"] == "test (ubuntu-latest, 3.12)"
    assert fe["step"] == "Run pytest"
    assert not fe["text"].startswith("2026-")


def test_crlf_log(fx):
    out = json.loads(run_script("extract_errors.py", fx("17-crlf-maven.log")).stdout)
    fe = out["first_error"]
    assert fe["text"] == "[ERROR] COMPILATION ERROR :"
    assert "\r" not in json.dumps(out)


def test_first_not_last_error(fx):
    out = json.loads(run_script("extract_errors.py", fx("01-assertion-pytest.log")).stdout)
    assert "test_total_with_discount" in out["first_error"]["text"]
    later = [c["text"] for c in out["cascades"]]
    assert any("test_order_summary" in t for t in later)
    assert out["first_error"]["line"] < min(c["line"] for c in out["cascades"])


def test_cascade_dedup_and_count(fx):
    out = json.loads(run_script("extract_errors.py", fx("15-cascade-missing-import.log")).stdout)
    assert "No module named 'shop.settings'" in out["first_error"]["text"]
    assert out["cascade_count"] >= 200
    # 200 lines that differ only by a number collapse into one cascade entry
    assert len(out["cascades"]) < 10


def test_no_errors_exit_1(fx):
    r = run_script("extract_errors.py", fx("20-no-errors.log"))
    assert r.returncode == 1
    assert json.loads(r.stdout)["first_error"] is None


def test_exit_code_only_fallback():
    out = extract_text("step one\nall good\n##[error]Process completed with exit code 3.\n")
    assert out["first_error"]["pattern"] == "exit-code"
    assert "note" in out["first_error"]
    assert out["exit_code_lines"][0]["exit_code"] == 3


def test_noise_is_ignored():
    text = "continue-on-error: true\n##[warning]Error: something deprecated\nFound 0 errors\nok\n"
    assert extract_text(text)["first_error"] is None


def test_unicode():
    text = "café ✓ build\n→ step\nError: não foi possível abrir ✗ arquivo\n"
    out = extract_text(text)
    assert out["first_error"]["text"] == "Error: não foi possível abrir ✗ arquivo"


def test_truncated_log_without_final_newline():
    text = "line\nTraceback (most recent call last):\n  File \"x.py\", line 1\nValueErr"
    out = extract_text(text)
    assert out["first_error"]["line"] == 2
    assert out["snippet_end"] if False else out["first_error"]["snippet_end"] == 4


def test_snippet_has_context():
    lines = [f"info {i}" for i in range(100)] + ["Error: boom"] + [f"after {i}" for i in range(100)]
    out = extract_text("\n".join(lines) + "\n", context=10)
    fe = out["first_error"]
    assert fe["line"] == 101
    assert fe["snippet_start"] == 91 and fe["snippet_end"] == 111
    assert len(fe["snippet"]) == 21


def test_first_error_by_job():
    text = (
        "lint\tRun ruff\t2026-12-09T10:00:00.0Z src/a.py:1:1: F401 unused\n"
        "test\tRun pytest\t2026-12-09T10:00:01.0Z E   assert 1 == 2\n"
    )
    out = extract_text(text)
    assert set(out["first_error_by_job"]) == {"lint", "test"}


def test_redact_flag(tmp_path):
    token = "gh" + "p_" + "A1b2C3d4" * 4 + "Zz9Y"
    log = tmp_path / "s.log"
    log.write_text(f"Error: auth failed with token {token}\n", encoding="utf-8")
    out = run_script("extract_errors.py", str(log), "--redact").stdout.decode()
    assert token not in out
    assert "[REDACTED:github-token]" in out


def test_huge_log_under_5_seconds(tmp_path):
    path = tmp_path / "huge.log"
    filler = "2026-12-09T10:00:00.1234567Z \x1b[32mok\x1b[0m processing item 0123456789 of the batch, everything fine\n"
    target = 50 * 1024 * 1024
    with open(path, "w", encoding="utf-8", newline="") as f:
        chunk = filler * 10000
        written = 0
        half = False
        while written < target:
            f.write(chunk)
            written += len(chunk)
            if not half and written > target // 2:
                f.write("2026-12-09T10:00:00.1Z Traceback (most recent call last):\n")
                half = True
        f.write("2026-12-09T10:00:00.1Z ##[error]Process completed with exit code 1.\n")
    start = time.perf_counter()
    with open(path, encoding="utf-8", newline=None) as f:
        out = ee.extract(f)
    elapsed = time.perf_counter() - start
    assert out["first_error"]["pattern"] == "python-traceback"
    assert out["total_lines"] > 400_000
    assert elapsed < 5.0, f"took {elapsed:.2f}s"
