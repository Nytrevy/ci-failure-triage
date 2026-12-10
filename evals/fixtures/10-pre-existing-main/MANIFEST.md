# Captured gh output for octo-demo/shop

This sandbox has no network and no `gh`. Each command below was run earlier; its output is in the listed file (paths relative to this folder).

| Command | File |
|---|---|
| `gh run view 301 --log-failed  (this PR)` | `run-301.log` |
| `gh run view 302 --log-failed  (latest main run)` | `main-run-302.log` |
| `gh pr diff 482` | `pr.diff` |
| `git log --format='%H %s (%ad)' -3 main` | `git-log-main.txt` |
| `run history (gh api)` | `history.json` |

`history.json` is in the format accepted by `flaky_check.py --fixture` (a map from `gh api` path to response). Use `--repo octo-demo/shop --workflow ci.yml`. Job name: `test`. PR branch: `feature/cart`.
