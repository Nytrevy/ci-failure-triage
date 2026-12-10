import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(ROOT, "scripts")
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
sys.path.insert(0, SCRIPTS)


def fixture(name: str) -> str:
    return os.path.join(FIXTURES, name)


def run_script(name: str, *args, stdin: str = None, env=None):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, name), *args],
        input=stdin.encode("utf-8") if stdin is not None else None,
        capture_output=True,
        env=env,
    )


@pytest.fixture
def fx():
    return fixture
