# gh cheatsheet

Exact commands, grouped by phase. Everything in the first four sections is read-only.
The last section mutates state: run those only after the user says yes in chat.

Replace `OWNER/REPO`; inside a clone you can drop `-R OWNER/REPO`.

## Preflight

```bash
gh --version                       # installed?
gh auth status                     # logged in? which scopes?
gh repo view -R OWNER/REPO --json nameWithOwner,defaultBranchRef --jq '.nameWithOwner + " " + .defaultBranchRef.name'
```

If `gh` is missing or not authenticated, do not try other credentials. Ask the user to
paste the failing job's log (or the run URL plus log) and say what you could not verify.

## Locate the failing run

```bash
# checks on a PR (the fastest overview)
gh pr checks 482 -R OWNER/REPO
gh pr view 482 -R OWNER/REPO --json headRefName,headRefOid,baseRefName,isCrossRepository,url

# newest runs of a branch, failures only
gh run list -R OWNER/REPO --branch feature/x --status failure --limit 5 \
  --json databaseId,workflowName,headSha,event,conclusion,createdAt,url

# default branch broken?
gh run list -R OWNER/REPO --branch main --limit 10 --json databaseId,workflowName,headSha,conclusion,createdAt

# a run's jobs and conclusions
gh run view RUN_ID -R OWNER/REPO --json jobs --jq '.jobs[] | [.databaseId, .name, .conclusion] | @tsv'
```

A run URL `https://github.com/OWNER/REPO/actions/runs/RUN_ID/job/JOB_ID` gives both ids.

## Fetch logs (failed jobs only)

```bash
bash scripts/fetch_failed_logs.sh -R OWNER/REPO -o "$SCRATCH" RUN_ID     # wraps the two below
gh run view RUN_ID -R OWNER/REPO --log-failed > "$SCRATCH/run-RUN_ID.log"
gh run view -R OWNER/REPO --job JOB_ID --log > "$SCRATCH/job-JOB_ID.log"  # one whole job, when needed
```

- `--log-failed` prints only failed steps, with `job<TAB>step<TAB>timestamp line` prefixes.
- Logs of runs older than the retention period (90 days by default) are gone; say so.
- An empty `--log-failed` usually means no job ran: workflow file error (category 10),
  a job skipped by `if:`, or a cancelled run.

## Run annotations (YAML errors, ##[error] summaries)

```bash
# check runs (jobs) of the commit, with their annotation counts
gh api repos/OWNER/REPO/commits/SHA/check-runs --jq '.check_runs[] | [.id, .name, .conclusion, .output.annotations_count] | @tsv'
gh api repos/OWNER/REPO/check-runs/CHECK_RUN_ID/annotations --jq '.[] | [.path, .start_line, .annotation_level, .message] | @tsv'

# workflow file at the failing commit
gh api repos/OWNER/REPO/contents/.github/workflows/ci.yml?ref=SHA --jq .content | base64 -d
```

For a run that never started, `gh run view RUN_ID` prints the workflow-file error and the
line, when GitHub knows it.

## Root cause: diff and external changes

```bash
gh pr diff 482 -R OWNER/REPO --name-only
gh pr diff 482 -R OWNER/REPO -- path/to/file      # (or: git diff BASE...HEAD -- path)
git log --oneline LAST_GREEN_SHA..FIRST_BAD_SHA   # commits between green and red
gh api repos/OWNER/REPO/compare/LAST_GREEN_SHA...FIRST_BAD_SHA --jq '.commits[] | [.sha[0:7], .commit.message] | @tsv'

# a dependency released in the window? (examples)
pip index versions httpx 2>/dev/null | head -2         # or: curl -s https://pypi.org/pypi/httpx/json | jq -r '.releases | keys[-3:]'
npm view left-pad time --json | tail -5

# runner image changes: the "Set up job" step prints the image version
grep -m3 -E "Image: |Version: " "$SCRATCH/run-RUN_ID.log"
```

## Mutating commands (only after an explicit yes)

```bash
gh run rerun RUN_ID -R OWNER/REPO --failed        # re-run failed jobs
gh run rerun RUN_ID -R OWNER/REPO --failed --debug
gh run cancel RUN_ID -R OWNER/REPO
gh pr comment 482 -R OWNER/REPO --body-file report.md   # redact first: python scripts/redact.py report.md
git switch -c fix/ci-<topic> && git commit && git push -u origin fix/ci-<topic>   # never the default branch
```

Ask for each one separately. Approval to re-run is not approval to push.
