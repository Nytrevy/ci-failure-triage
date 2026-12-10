#!/usr/bin/env bash
# fetch_failed_logs.sh - download only the failed jobs' logs of a GitHub Actions run.
#
# Usage:
#   fetch_failed_logs.sh [options] RUN_ID
#   fetch_failed_logs.sh [options] --pr NUMBER      # newest failing run of a PR
#   fetch_failed_logs.sh [options] --branch NAME    # newest failing run of a branch
#
# Options:
#   -R, --repo OWNER/NAME   repository (default: the current directory's repo)
#   -o, --out DIR           output directory (default: ./ci-triage-logs)
#   -j, --job JOB_ID        fetch one job's full log instead of --log-failed
#   -n, --dry-run           print the gh commands without running them
#   -h, --help              show this help
#
# Writes:
#   DIR/run-<id>.meta.json   run metadata (jobs, conclusion, head SHA, branch, event, url)
#   DIR/run-<id>.log         failed-step logs from `gh run view --log-failed`
#
# Read-only: it never re-runs, cancels or edits anything.
# Exit codes: 0 ok, 1 run has no failed-job logs (e.g. workflow file invalid),
#             2 usage error or gh missing, 3 gh error (auth, network, not found).
set -euo pipefail

GH_BIN="${GH_BIN:-gh}"
REPO=""
OUT="./ci-triage-logs"
JOB=""
DRY_RUN=0
RUN_ID=""
PR=""
BRANCH=""

usage() { sed -n '2,23p' "$0" | sed 's/^# \{0,1\}//'; }
die() { printf 'fetch_failed_logs: %s\n' "$2" >&2; exit "$1"; }

while [ $# -gt 0 ]; do
  case "$1" in
    -R|--repo)    [ $# -ge 2 ] || die 2 "$1 needs a value"; REPO="$2"; shift 2 ;;
    -o|--out)     [ $# -ge 2 ] || die 2 "$1 needs a value"; OUT="$2"; shift 2 ;;
    -j|--job)     [ $# -ge 2 ] || die 2 "$1 needs a value"; JOB="$2"; shift 2 ;;
    --pr)         [ $# -ge 2 ] || die 2 "$1 needs a value"; PR="$2"; shift 2 ;;
    --branch)     [ $# -ge 2 ] || die 2 "$1 needs a value"; BRANCH="$2"; shift 2 ;;
    -n|--dry-run) DRY_RUN=1; shift ;;
    -h|--help)    usage; exit 0 ;;
    -*)           die 2 "unknown option: $1 (see --help)" ;;
    *)            [ -z "$RUN_ID" ] || die 2 "only one RUN_ID allowed"; RUN_ID="$1"; shift ;;
  esac
done

if [ -z "$RUN_ID" ] && [ -z "$PR" ] && [ -z "$BRANCH" ]; then
  usage >&2
  die 2 "give a RUN_ID, --pr or --branch"
fi
case "$RUN_ID" in ''|*[!0-9]*) [ -z "$RUN_ID" ] || die 2 "RUN_ID must be numeric: $RUN_ID" ;; esac

repo_args=()
[ -n "$REPO" ] && repo_args=(--repo "$REPO")

run() {
  if [ "$DRY_RUN" -eq 1 ]; then
    printf '+ %s\n' "$*"
  else
    "$@"
  fi
}

if [ "$DRY_RUN" -eq 0 ] && ! command -v "$GH_BIN" >/dev/null 2>&1; then
  die 2 "gh CLI not found. Install it (https://cli.github.com) or paste the failing job's log instead."
fi

if [ "$DRY_RUN" -eq 0 ] && ! "$GH_BIN" auth status >/dev/null 2>&1; then
  die 3 "gh is not authenticated. Ask the user to run 'gh auth login'; until then, work from pasted logs."
fi

# Resolve a run id from a PR or branch.
if [ -z "$RUN_ID" ]; then
  if [ -n "$PR" ]; then
    if [ "$DRY_RUN" -eq 1 ]; then
      BRANCH="<head branch of PR $PR>"
      run "$GH_BIN" pr view "$PR" "${repo_args[@]}" --json headRefName --jq .headRefName
    else
      BRANCH="$("$GH_BIN" pr view "$PR" "${repo_args[@]}" --json headRefName --jq .headRefName)" \
        || die 3 "could not read PR $PR"
    fi
  fi
  if [ "$DRY_RUN" -eq 1 ]; then
    run "$GH_BIN" run list "${repo_args[@]}" --branch "$BRANCH" --status failure --limit 1 --json databaseId --jq '.[0].databaseId'
    RUN_ID="<run-id>"
  else
    RUN_ID="$("$GH_BIN" run list "${repo_args[@]}" --branch "$BRANCH" --status failure --limit 1 \
      --json databaseId --jq '.[0].databaseId')" || die 3 "could not list runs for branch $BRANCH"
    if [ -z "$RUN_ID" ] || [ "$RUN_ID" = "null" ]; then
      die 1 "no failed run found for branch $BRANCH"
    fi
  fi
fi

meta="$OUT/run-$RUN_ID.meta.json"
log="$OUT/run-$RUN_ID.log"
run mkdir -p "$OUT"

fields="databaseId,displayTitle,workflowName,event,headBranch,headSha,conclusion,status,url,attempt,jobs"
if [ "$DRY_RUN" -eq 1 ]; then
  run "$GH_BIN" run view "$RUN_ID" "${repo_args[@]}" --json "$fields" ">" "$meta"
  if [ -n "$JOB" ]; then
    run "$GH_BIN" run view "${repo_args[@]}" --job "$JOB" --log ">" "$log"
  else
    run "$GH_BIN" run view "$RUN_ID" "${repo_args[@]}" --log-failed ">" "$log"
  fi
  exit 0
fi

"$GH_BIN" run view "$RUN_ID" "${repo_args[@]}" --json "$fields" > "$meta" \
  || die 3 "could not read run $RUN_ID (wrong id, repo, or no access)"

if [ -n "$JOB" ]; then
  "$GH_BIN" run view "${repo_args[@]}" --job "$JOB" --log > "$log" || die 3 "could not fetch log of job $JOB"
else
  "$GH_BIN" run view "$RUN_ID" "${repo_args[@]}" --log-failed > "$log" || die 3 "could not fetch failed logs of run $RUN_ID"
fi

bytes=$(wc -c < "$log" | tr -d ' ')
lines=$(wc -l < "$log" | tr -d ' ')
printf 'run %s: metadata -> %s\n' "$RUN_ID" "$meta"
printf 'run %s: failed-job log -> %s (%s lines, %s bytes)\n' "$RUN_ID" "$log" "$lines" "$bytes"
if [ "$bytes" -eq 0 ]; then
  printf 'run %s: no job logs. If no job started, the workflow file is probably invalid: check the run annotations\n' "$RUN_ID" >&2
  printf '  (gh api repos/{owner}/{repo}/check-suites/<id>/check-runs, or the run page) and the workflow YAML.\n' >&2
  exit 1
fi
printf 'next: python scripts/extract_errors.py %s\n' "$log"
