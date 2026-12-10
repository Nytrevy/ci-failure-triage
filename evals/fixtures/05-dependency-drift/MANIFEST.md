# Captured gh output for octo-demo/shop

This sandbox has no network and no `gh`. Each command below was run earlier; its output is in the listed file (paths relative to this folder).

| Command | File |
|---|---|
| `gh run view 9876543250 --log-failed  (nightly, 2026-12-10 06:00)` | `run-9876543250.log` |
| `gh run view 9876543150 --log  (nightly, 2026-12-09 06:00, green)` | `run-9876543150-yesterday.log` |
| `cat requirements.txt` | `requirements.txt` |
| `curl https://pypi.org/pypi/httpx/json (trimmed)` | `pypi-httpx.json` |
| `git log -1 main` | `git-log.txt` |
| `run history (gh api)` | `history.json` |

`history.json` is in the format accepted by `flaky_check.py --fixture` (a map from `gh api` path to response). Use `--repo octo-demo/shop --workflow ci.yml`.
