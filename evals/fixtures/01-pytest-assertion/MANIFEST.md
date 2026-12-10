# Captured gh output for octo-demo/shop

This sandbox has no network and no `gh`. Each command below was run earlier; its output is in the listed file (paths relative to this folder).

| Command | File |
|---|---|
| `gh pr checks 482` | `pr-checks.txt` |
| `gh pr view 482 --json …` | `pr-view.json` |
| `gh run view 9876543210 --log-failed` | `run-9876543210.log` |
| `gh pr diff 482` | `pr.diff` |
| `run history (gh api)` | `history.json` |

`history.json` is in the format accepted by `flaky_check.py --fixture` (a map from `gh api` path to response). Use `--repo octo-demo/shop --workflow ci.yml`.
