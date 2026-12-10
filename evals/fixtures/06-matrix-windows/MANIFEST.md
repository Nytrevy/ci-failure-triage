# Captured gh output for octo-demo/shop

This sandbox has no network and no `gh`. Each command below was run earlier; its output is in the listed file (paths relative to this folder).

| Command | File |
|---|---|
| `gh pr checks 482` | `pr-checks.txt` |
| `gh run view 501 --log-failed` | `run-501.log` |
| `gh pr diff 482` | `pr.diff` |
| `run history (gh api)` | `history.json` |

`history.json` is in the format accepted by `flaky_check.py --fixture` (a map from `gh api` path to response). Use `--repo octo-demo/shop --workflow ci.yml`. PR branch: `feature/cart`; run id 501.
