# Flaky vs real

Calling a real regression "flaky" ships a bug. Calling a flaky test "real" wastes an
afternoon. Decide from history, not from the shape of the error. `scripts/flaky_check.py`
gathers the history and applies these rules; this file explains them and gives the raw
queries for when you need to look yourself.

## Decision rules (first match wins)

| # | Evidence | Verdict | Confidence |
|---|---|---|---|
| 1 | The same SHA failed and then passed (re-run, or a duplicate trigger) for this job | **flaky** | High |
| 2 | The same job is failing on the default branch now (and the PR is not on the default branch) | **pre-existing**; name the first bad commit | High if ≥2 consecutive red runs on default, else Medium |
| 3 | Only one matrix cell failed; the other cells passed on the same SHA | **environment-specific (real)**, not flaky by default | Medium until the cause is found |
| 4 | Same job/test failed on ≥2 unrelated PRs/branches in the last 14 days | **flaky or pre-existing** | Medium (2 branches) to High (≥3) |
| 5 | Other commits in the window flipped fail↔pass, but not this one | **possibly flaky** | Medium |
| 6 | Fails deterministically at the same line, and the diff touches that code path | **real** | High (needs the diff check, which the script cannot do) |
| 7 | No flaky evidence, diff not yet checked | **likely real** | Medium |
| — | No usable history (new workflow, renamed job, rate limit) | **unknown**; say so | Low |

Notes:
- "Unrelated" means a different branch/PR whose diff does not touch the failing code.
- A test that passes on re-run but fails on every *new* SHA of this branch is real and
  timing-dependent, not flaky. Look at the pattern across SHAs, not just one flip.
- Re-running to "check if it is flaky" mutates state (it consumes minutes and replaces
  the visible result). Ask the user first.

## Running the script

```bash
python scripts/flaky_check.py --repo OWNER/REPO --workflow ci.yml \
  --job "test (ubuntu-latest, 3.12)" --sha <head_sha> --branch <head_branch> \
  --run-id <failing_run_id> --test "tests/test_x.py::test_y" --days 14
```

- `--job` matches matrix cells by prefix (`test` matches `test (ubuntu-latest, 3.12)`); add `--exact` to stop that.
- `--run-id` adds the matrix sibling comparison (rule 3).
- `--test` looks for the test name in the failed jobs' check-run annotations (best effort; not
  every runner emits annotations, so absence is not evidence).
- Exit 3 with `"error": "rate_limited"` means stop and report history as not verified.

## Raw `gh api` queries

```bash
# default branch
gh api repos/OWNER/REPO --jq .default_branch

# recent runs of one workflow (newest first), last 14 days
gh api -X GET repos/OWNER/REPO/actions/workflows/ci.yml/runs \
  -f per_page=30 -f created=">=$(date -u -d '14 days ago' +%F)" \
  --jq '.workflow_runs[] | [.id, .head_sha[0:7], .head_branch, .event, .run_attempt, .conclusion, .created_at] | @tsv'

# every run for one commit (catches re-runs and duplicate triggers)
gh api -X GET repos/OWNER/REPO/actions/runs -f head_sha=<SHA> \
  --jq '.workflow_runs[] | [.id, .name, .run_attempt, .conclusion] | @tsv'

# jobs of a run, and of an earlier attempt of the same run
gh api repos/OWNER/REPO/actions/runs/<RUN_ID>/jobs --jq '.jobs[] | [.id, .name, .conclusion] | @tsv'
gh api repos/OWNER/REPO/actions/runs/<RUN_ID>/attempts/1/jobs --jq '.jobs[] | [.name, .conclusion] | @tsv'

# default-branch health for the workflow
gh run list -R OWNER/REPO --workflow ci.yml --branch main --limit 10 \
  --json databaseId,headSha,conclusion,createdAt

# annotations of one failed job (test names often appear here)
gh api repos/OWNER/REPO/check-runs/<JOB_ID>/annotations --jq '.[] | [.path, .start_line, .message] | @tsv'

# rate limit left
gh api rate_limit --jq .resources.core
```

On macOS use `date -u -v-14d +%F`.

## Reporting the numbers

Always give the counts, not just the verdict: "failed 4 of the last 12 runs, on 3
unrelated branches (fix/typo, feat/search, chore/deps); the same SHA 1a2b3c4 passed on
re-run (attempt 2)". The user can check counts; they cannot check an adjective.
