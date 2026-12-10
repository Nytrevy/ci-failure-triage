import os
import shutil
import subprocess

import pytest

from conftest import SCRIPTS

SCRIPT = os.path.join(SCRIPTS, "fetch_failed_logs.sh")
BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(BASH is None, reason="bash not available")


def sh(*args, env_extra=None, cwd=None):
    env = dict(os.environ)
    env.update(env_extra or {})
    return subprocess.run([BASH, SCRIPT, *args], capture_output=True, text=True, env=env, cwd=cwd)


def make_fake_gh(tmp_path, body):
    gh = tmp_path / "fakegh"
    with open(gh, "w", encoding="utf-8", newline="\n") as f:  # Path.write_text(newline=) needs 3.10+
        f.write("#!/usr/bin/env bash\n" + body)
    gh.chmod(0o755)
    return str(gh).replace("\\", "/")


def test_help():
    r = sh("--help")
    assert r.returncode == 0
    assert "--log-failed" in r.stdout


def test_usage_error_without_target():
    assert sh().returncode == 2


def test_non_numeric_run_id():
    assert sh("abc").returncode == 2


def test_gh_absent_exit_2():
    r = sh("123", env_extra={"GH_BIN": "definitely-not-gh-xyz"})
    assert r.returncode == 2
    assert "gh CLI not found" in r.stderr


def test_dry_run_prints_commands_without_gh(tmp_path):
    r = sh("--dry-run", "-R", "octo/app", "-o", str(tmp_path / "out"), "987",
           env_extra={"GH_BIN": "definitely-not-gh-xyz"})
    assert r.returncode == 0
    assert "run view 987 --repo octo/app --log-failed" in r.stdout
    assert not (tmp_path / "out").exists()


def test_dry_run_pr_resolution():
    r = sh("--dry-run", "--pr", "482")
    assert r.returncode == 0
    assert "pr view 482" in r.stdout and "--status failure" in r.stdout


@pytest.mark.skipif(os.name == "nt", reason="fake gh shim needs POSIX exec")
def test_success_with_fake_gh(tmp_path):
    gh = make_fake_gh(tmp_path, (
        'case "$*" in\n'
        '  "auth status") exit 0 ;;\n'
        '  *--json*) echo \'{"databaseId": 5}\' ;;\n'
        '  *--log-failed*) printf "test\\tRun pytest\\t2026-12-09T10:00:00.0Z E   assert 1 == 2\\n" ;;\n'
        'esac\n'))
    out = tmp_path / "logs"
    r = sh("-o", str(out), "5", env_extra={"GH_BIN": gh})
    assert r.returncode == 0, r.stderr
    assert (out / "run-5.log").read_text().startswith("test\tRun pytest")
    assert (out / "run-5.meta.json").exists()


@pytest.mark.skipif(os.name == "nt", reason="fake gh shim needs POSIX exec")
def test_unauthenticated_exit_3(tmp_path):
    gh = make_fake_gh(tmp_path, 'echo "You are not logged in" >&2; exit 1\n')
    r = sh("5", env_extra={"GH_BIN": gh})
    assert r.returncode == 3
    assert "not authenticated" in r.stderr


@pytest.mark.skipif(os.name == "nt", reason="fake gh shim needs POSIX exec")
def test_empty_log_exit_1(tmp_path):
    gh = make_fake_gh(tmp_path, (
        'case "$*" in\n'
        '  "auth status") exit 0 ;;\n'
        '  *--json*) echo "{}" ;;\n'
        '  *) : ;;\n'
        'esac\n'))
    r = sh("-o", str(tmp_path / "o"), "6", env_extra={"GH_BIN": gh})
    assert r.returncode == 1
    assert "workflow file is probably invalid" in r.stderr


@pytest.mark.skipif(shutil.which("shellcheck") is None, reason="shellcheck not installed")
def test_shellcheck_clean():
    r = subprocess.run(["shellcheck", SCRIPT], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
