import pytest

import redact
from conftest import run_script

# Fake secrets are assembled at runtime so no secret-shaped literal sits in
# the repository (keeps secret scanners and push protection quiet).
GH = "gh" + "p_" + "Ab3dEf6hIj9lMn2pQr5tUv8xYz1bCd4fGh7j"
GHS = "gh" + "s_" + "Zy9xWv8uTs7rQp6oNm5lKj4iHg3fEd2cBa1Z"
PAT = "github" + "_pat_" + "11ABCDEFG0" + "x" * 72
AWS_ID = "AK" + "IA" + "QWERTYUIOPASDFGH"
AWS_SECRET = "wJalrXUtnFEMI/K7MDENG/bPxRfiCY" + "abcdefghij"
SLACK = "xo" + "xb-" + "123456789012-1234567890123-AbCdEfGhIjKlMnOpQrStUvWx"
WEBHOOK = "https://hooks.slack.com/" + "services/T000/B000/XXXXXXXXXXXXXXXX"
JWT = "ey" + "JhbGciOiJIUzI1NiJ9" + ".ey" + "JzdWIiOiIxMjM0NTY3ODkwIn0" + ".dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"
PEM = "-----BEGIN RSA " + "PRIVATE KEY-----\nMIIEowIBAAKCAQEA0Z3VS5JJcds3xfn\n-----END RSA " + "PRIVATE KEY-----"


@pytest.mark.parametrize("text,secret,kind", [
    (f"token={GH}", GH, "github-token"),
    (f"GITHUB_TOKEN {GHS}", GHS, "github-token"),
    (f"using {PAT}", PAT, "github-token"),
    (f"AWS_ACCESS_KEY_ID={AWS_ID}", AWS_ID, "aws-access-key-id"),
    (f"aws_secret_access_key = {AWS_SECRET}", AWS_SECRET, "aws-secret-key"),
    (f"slack {SLACK}", SLACK, "slack-token"),
    (f"curl -X POST {WEBHOOK}", WEBHOOK, "slack-webhook"),
    (f"jwt {JWT}", JWT, "jwt"),
    (f"key:\n{PEM}\nend", "MIIEowIBAAKCAQEA0Z3VS5JJcds3xfn", "private-key"),
    ("Authorization: Bearer abc123def456ghi789", "abc123def456ghi789", "authorization-header"),
    ("authorization: Basic dXNlcjpwYXNzd29yZA==", "dXNlcjpwYXNzd29yZA==", "authorization-header"),
    ("git clone https://user:s3cr3tpass@example.com/r.git", "s3cr3tpass", "url-credentials"),
    ("DB_PASSWORD=hunter2hunter2", "hunter2hunter2", "generic-secret"),
])
def test_each_pattern(text, secret, kind):
    r = redact.Redactor()
    out = r.redact(text)
    assert secret not in out
    assert f"[REDACTED:{kind}]" in out


def test_add_mask_value_masked_everywhere():
    text = "::add-mask::sup3r-v4lue\nconnecting with sup3r-v4lue to db\n"
    out = redact.redact_text(text)
    assert "sup3r-v4lue" not in out
    assert out.count("[REDACTED:add-mask]") == 2


def test_commit_shas_untouched():
    text = ("HEAD is now at 1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b\n"
            "sha256:9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08\n"
            "short 1a2b3c4\n")
    assert redact.redact_text(text) == text


def test_masked_placeholder_untouched():
    text = "GITHUB_TOKEN: ***\npassword: ***\n"
    assert redact.redact_text(text) == text


def test_idempotent():
    text = f"Authorization: token {GH}\npassword={AWS_SECRET}\n{PEM}\n::add-mask::abcdef\nabcdef\n{JWT}"
    once = redact.redact_text(text)
    assert redact.redact_text(once) == once


def test_check_mode_exit_codes(tmp_path):
    clean = tmp_path / "clean.txt"
    clean.write_text("nothing to see\n")
    dirty = tmp_path / "dirty.txt"
    dirty.write_text(f"x {GH}\n")
    assert run_script("redact.py", "--check", str(clean)).returncode == 0
    assert run_script("redact.py", "--check", str(dirty)).returncode == 1
    assert run_script("redact.py", "missing.txt").returncode == 2


def test_stdin_roundtrip():
    r = run_script("redact.py", "-", stdin=f"a {GH} b\n")
    assert r.returncode == 0
    assert r.stdout.decode() == "a [REDACTED:github-token] b\n"


def test_help():
    assert run_script("redact.py", "--help").returncode == 0
