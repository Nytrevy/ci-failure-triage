#!/usr/bin/env python3
"""Decide flaky vs real from a job's run history.

Queries recent runs of a workflow through `gh api` (the only network path),
finds the given job in each run, and reports:
  * pass/fail counts over the window (default 14 days, 30 runs)
  * same-SHA flips: a commit whose job both failed and passed (re-runs or
    duplicate triggers) - the strongest flakiness signal
  * failures on other, unrelated branches/PRs
  * default-branch health: is the job red there too, and since which commit
  * matrix siblings in the current run (with --run-id): which cells failed
  * test-level hits (with --test): failed jobs whose annotations name the test

and a verdict following references/flaky-vs-real.md:
  flaky | pre-existing | flaky-or-pre-existing | likely-real | insufficient-history

Offline / tests: --fixture FILE replaces gh with a JSON file mapping API paths
to responses, e.g. {"repos/o/r/actions/workflows/ci.yml/runs": {...}}.

Exit codes: 0 verdict produced, 1 no usable history, 2 usage error,
3 gh/API error (rate limit, auth, not found), 4 gh not installed.

Examples:
  python flaky_check.py --repo octo/app --workflow ci.yml --job test --sha 1a2b3c4
  python flaky_check.py --repo octo/app --workflow ci.yml --job "test (ubuntu-latest, 3.12)" \\
      --test tests/test_api.py::test_retry --run-id 9876543210 --branch feature/x
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import subprocess
import sys


class ApiError(Exception):
    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


def _check_message(path: str, data):
    if isinstance(data, dict) and "message" in data and len(data) <= 3 and not any(
            k in data for k in ("workflow_runs", "jobs", "total_count")):
        msg = str(data["message"])
        kind = "rate_limited" if "rate limit" in msg.lower() else (
            "not_found" if "not found" in msg.lower() else "api_error")
        raise ApiError(kind, f"{path}: {msg}")
    return data


class GhApi:
    def __init__(self, gh_bin: str = "gh"):
        self.gh = shutil.which(gh_bin)
        if not self.gh:
            raise ApiError("gh_missing", "gh CLI not found. Install it from https://cli.github.com "
                                         "or paste the run logs/history instead.")

    def get(self, path: str, params: dict | None = None):
        cmd = [self.gh, "api", "-X", "GET", path]
        for k, v in (params or {}).items():
            cmd += ["-f", f"{k}={v}"]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if p.returncode != 0:
            err = (p.stderr or p.stdout or "").strip()
            low = err.lower()
            kind = ("rate_limited" if "rate limit" in low else
                    "auth" if ("auth login" in low or "401" in low or "bad credentials" in low) else
                    "not_found" if "404" in low or "not found" in low else "api_error")
            raise ApiError(kind, f"gh api {path} failed: {err[:300]}")
        return _check_message(path, json.loads(p.stdout or "null"))


class FixtureApi:
    def __init__(self, path: str):
        with open(path, encoding="utf-8") as f:
            self.data = json.load(f)
        self.responses = self.data.get("responses", self.data)

    def get(self, path: str, params: dict | None = None):
        if path not in self.responses:
            raise ApiError("not_found", f"fixture has no response for {path}")
        return _check_message(path, self.responses[path])


def _job_matches(name: str, want: str, exact: bool) -> bool:
    return name == want if exact else (name == want or name.startswith(want + " (") or want in name)


def _base(name: str) -> str:
    return name.split(" (", 1)[0]


def analyze(api, repo: str, workflow: str | None, job: str | None, sha: str | None,
            branch: str | None, test: str | None, run_id: int | None, days: int, limit: int,
            exact: bool, now: dt.datetime | None = None) -> dict:
    now = now or dt.datetime.now(dt.timezone.utc)
    since = (now - dt.timedelta(days=days)).strftime("%Y-%m-%d")
    repo_info = api.get(f"repos/{repo}")
    default_branch = repo_info.get("default_branch", "main")
    runs_path = f"repos/{repo}/actions/workflows/{workflow}/runs" if workflow else f"repos/{repo}/actions/runs"
    runs = (api.get(runs_path, {"per_page": limit, "created": f">={since}"}) or {}).get("workflow_runs", [])[:limit]

    history = []
    for r in runs:
        if r.get("status") != "completed":
            continue
        conclusion, job_id, job_name = r.get("conclusion"), None, None
        if job:
            jobs = (api.get(f"repos/{repo}/actions/runs/{r['id']}/jobs", {"per_page": 100}) or {}).get("jobs", [])
            hits = [j for j in jobs if _job_matches(j.get("name", ""), job, exact)]
            if not hits:
                continue
            bad = [j for j in hits if j.get("conclusion") in ("failure", "timed_out", "cancelled")]
            pick = bad[0] if bad else hits[0]
            conclusion, job_id, job_name = pick.get("conclusion"), pick.get("id"), pick.get("name")
        entry = {
            "run_id": r["id"], "sha": r.get("head_sha", ""), "branch": r.get("head_branch"),
            "event": r.get("event"), "attempt": r.get("run_attempt", 1), "conclusion": conclusion,
            "created_at": r.get("created_at"), "job_id": job_id, "job_name": job_name,
            "prs": [pr.get("number") for pr in r.get("pull_requests") or []],
        }
        # A re-run keeps the run id; earlier attempts may have a different result.
        if entry["attempt"] and entry["attempt"] > 1:
            prev = []
            for n in range(1, entry["attempt"]):
                try:
                    if job:
                        aj = (api.get(f"repos/{repo}/actions/runs/{r['id']}/attempts/{n}/jobs") or {}).get("jobs", [])
                        aj = [j for j in aj if _job_matches(j.get("name", ""), job, exact)]
                        if aj:
                            prev.append(aj[0].get("conclusion"))
                    else:
                        prev.append((api.get(f"repos/{repo}/actions/runs/{r['id']}/attempts/{n}") or {}).get("conclusion"))
                except ApiError as e:
                    if e.kind == "rate_limited":
                        raise
            entry["previous_attempts"] = prev
        history.append(entry)

    if not history:
        return {"verdict": "insufficient-history", "confidence": "Low", "default_branch": default_branch,
                "runs_examined": 0, "window_days": days,
                "reason": "No completed runs of this workflow/job in the window. Widen --days or check the names."}

    def failed(c):
        return c in ("failure", "timed_out")

    # same-SHA flips
    by_sha: dict = {}
    for h in history:
        results = list(h.get("previous_attempts", [])) + [h["conclusion"]]
        by_sha.setdefault(h["sha"], []).extend(results)
    flips = {s: c for s, c in by_sha.items() if any(failed(x) for x in c) and "success" in c}
    current_flip = None
    if sha:
        for s, c in by_sha.items():
            if s.startswith(sha) or sha.startswith(s):
                current_flip = {"sha": s, "results": c, "flipped": s in flips}

    # other branches
    fails = [h for h in history if failed(h["conclusion"])]
    other = sorted({h["branch"] for h in fails if h["branch"] not in (branch, default_branch)})

    # default branch
    db = sorted([h for h in history if h["branch"] == default_branch and h["event"] in ("push", "schedule", "workflow_dispatch")],
                key=lambda h: h["created_at"] or "", reverse=True)
    streak = []
    for h in db:
        if failed(h["conclusion"]):
            streak.append(h)
        else:
            break
    last_green = next((h for h in db if h["conclusion"] == "success"), None)
    default_info = {
        "runs": len(db), "failures": sum(1 for h in db if failed(h["conclusion"])),
        "latest_conclusion": db[0]["conclusion"] if db else None,
        "failing_streak": len(streak),
        "first_bad_sha": streak[-1]["sha"] if streak else None,
        "first_bad_run": streak[-1]["run_id"] if streak else None,
        "last_green_sha": last_green["sha"] if last_green else None,
    }

    # matrix siblings in the current run
    matrix = None
    if run_id and job:
        jobs = (api.get(f"repos/{repo}/actions/runs/{run_id}/jobs", {"per_page": 100}) or {}).get("jobs", [])
        sib = [j for j in jobs if _base(j.get("name", "")) == _base(job)]
        if len(sib) > 1:
            matrix = {"failed_cells": [j["name"] for j in sib if failed(j.get("conclusion"))],
                      "passed_cells": [j["name"] for j in sib if j.get("conclusion") == "success"]}

    # test-level evidence from check-run annotations
    test_hits = None
    if test:
        test_hits = {"checked_jobs": 0, "runs_mentioning_test": [], "branches_mentioning_test": []}
        for h in fails[:20]:
            if not h["job_id"]:
                continue
            try:
                ann = api.get(f"repos/{repo}/check-runs/{h['job_id']}/annotations") or []
            except ApiError as e:
                if e.kind == "rate_limited":
                    raise
                continue
            test_hits["checked_jobs"] += 1
            if any(test in (a.get("message", "") + a.get("title", "") + a.get("path", "")) for a in ann):
                test_hits["runs_mentioning_test"].append(h["run_id"])
                if h["branch"] not in test_hits["branches_mentioning_test"]:
                    test_hits["branches_mentioning_test"].append(h["branch"])

    # verdict (rules from references/flaky-vs-real.md, first match wins)
    evidence_branches = other
    if test_hits is not None and test_hits["checked_jobs"]:
        evidence_branches = [b for b in test_hits["branches_mentioning_test"] if b not in (branch, default_branch)]
    on_default_branch = branch is None or branch == default_branch
    if current_flip and current_flip["flipped"]:
        verdict, conf, why = "flaky", "High", "The same commit both failed and passed this job."
    elif not on_default_branch and default_info["latest_conclusion"] in ("failure", "timed_out"):
        verdict = "pre-existing"
        conf = "High" if default_info["failing_streak"] >= 2 else "Medium"
        why = (f"The job is also failing on {default_branch} ({default_info['failing_streak']} latest runs); "
               f"first bad commit candidate {default_info['first_bad_sha']}.")
    elif matrix and len(matrix["failed_cells"]) == 1 and matrix["passed_cells"]:
        verdict, conf, why = "likely-real", "Medium", (
            "Only one matrix cell failed: environment-specific until proven otherwise, not flaky by default.")
    elif len(evidence_branches) >= 2:
        verdict = "flaky-or-pre-existing"
        conf = "High" if len(evidence_branches) >= 3 else "Medium"
        why = f"The same job/test failed on {len(evidence_branches)} unrelated branches in {days} days."
    elif flips:
        verdict, conf, why = "flaky", "Medium", f"{len(flips)} other commit(s) flipped between fail and pass."
    else:
        verdict, conf, why = "likely-real", "Medium", (
            "No flaky evidence in history. Confirm by tying the error to the diff before calling it High.")

    return {
        "verdict": verdict, "confidence": conf, "reason": why,
        "repo": repo, "workflow": workflow, "job": job, "test": test, "window_days": days,
        "default_branch": default_branch, "runs_examined": len(history),
        "passes": sum(1 for h in history if h["conclusion"] == "success"),
        "failures": len(fails),
        "current_sha": current_flip,
        "same_sha_flips": [{"sha": s, "results": c} for s, c in flips.items()],
        "failing_other_branches": other,
        "default_branch_health": default_info,
        "matrix": matrix,
        "test_level": test_hits,
        "runs": [{k: h[k] for k in ("run_id", "sha", "branch", "event", "attempt", "conclusion", "created_at")}
                 for h in history],
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog="Exit codes: 0 verdict, 1 no history, 2 usage, 3 gh/API error, 4 gh missing.")
    p.add_argument("--repo", required=True, help="owner/name")
    p.add_argument("--workflow", help="workflow file name (ci.yml) or id; default: all workflows")
    p.add_argument("--job", help="job name; matrix cells match by prefix unless --exact")
    p.add_argument("--exact", action="store_true", help="match the job name exactly")
    p.add_argument("--sha", help="commit SHA of the failing run (detects same-SHA re-runs)")
    p.add_argument("--branch", help="branch of the failing run (excluded from 'other branches')")
    p.add_argument("--test", help="test name to look for in failed jobs' annotations")
    p.add_argument("--run-id", type=int, help="failing run id, to compare matrix siblings")
    p.add_argument("--days", type=int, default=14, help="history window in days (default 14)")
    p.add_argument("--limit", type=int, default=30, help="max runs to examine (default 30)")
    p.add_argument("--fixture", help="JSON file of canned API responses instead of calling gh")
    p.add_argument("--gh", default="gh", help=argparse.SUPPRESS)
    p.add_argument("--now", help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    if args.days < 1 or args.limit < 1 or "/" not in args.repo:
        p.error("--repo must be owner/name; --days and --limit must be >= 1")
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        api = FixtureApi(args.fixture) if args.fixture else GhApi(args.gh)
        now = dt.datetime.fromisoformat(args.now.replace("Z", "+00:00")) if args.now else None
        result = analyze(api, args.repo, args.workflow, args.job, args.sha, args.branch, args.test,
                         args.run_id, args.days, args.limit, args.exact, now)
    except ApiError as e:
        print(json.dumps({"error": e.kind, "message": str(e),
                          "hint": {"rate_limited": "Wait for the rate limit to reset (gh api rate_limit) or narrow --limit.",
                                   "auth": "Run `gh auth status`; the user must log in themselves.",
                                   "gh_missing": "Fall back to pasted logs and say history was not verified."}.get(e.kind, "")}),
              file=sys.stdout)
        return 4 if e.kind == "gh_missing" else 3
    except (OSError, ValueError) as e:
        print(json.dumps({"error": "input", "message": str(e)}))
        return 2
    print(json.dumps(result, indent=2))
    return 1 if result["verdict"] == "insufficient-history" else 0


if __name__ == "__main__":
    sys.exit(main())
