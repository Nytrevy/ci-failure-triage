# ci-failure-triage

**An Agent Skill that turns "CI is red" into a root cause, a confidence level and the smallest safe fix, backed by evidence from the logs and the run history.**

[![CI](https://github.com/Nytrevy/ci-failure-triage/actions/workflows/ci.yml/badge.svg)](https://github.com/Nytrevy/ci-failure-triage/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)

## Before / after

**You:** `my PR 512 is red again, test_delivery_retry failed. I re-ran it and it passed. did I break it?`

**Without the skill**, a typical answer reads the last lines of the log and guesses:

> The test `test_delivery_retry` failed with a timeout. This could be a flaky test. Try re-running it, or add a retry decorator so it doesn't block your PR.

**With the skill**, Claude fetches only the failed job's log, finds the first real error, checks history and reports:

```text
Category      Flaky test (#2) — Confidence: High
First error   tests/test_delivery.py::test_delivery_retry — TimeoutError: no ack after 2.0s
              (job "test (3.12)", step "Run pytest", line 1184)
Evidence      - Same SHA a1b2c3d failed in attempt 1 and passed in attempt 2
              - The same test failed on 3 other branches this week (feat/cart, fix/tax, main)
              - Your diff does not touch src/delivery/ or its fixtures
Root cause    The test waits a fixed 2 s for an async ack; under load the ack arrives later.
Fix           Await the ack event instead of sleeping (tests/test_delivery.py:41).
              Workaround only: mark it flaky with a tracking issue — this hides the race.
Not verified  Whether the race also exists in production code paths.
Next step     Want me to draft the fix? (I won't re-run or push anything without asking.)
```

## What it does

```mermaid
flowchart LR
    A[Locate the run<br/>PR, branch, URL or pasted log] --> B[Fetch failed-job logs only<br/>fetch_failed_logs.sh]
    B --> C[First real error + cascades<br/>extract_errors.py]
    C --> D[Classify into 15 categories<br/>classify_failure.py]
    D --> E{Flaky or real?<br/>flaky_check.py}
    E -->|real| F[Root cause<br/>diff, deps, runner, workflow]
    E -->|flaky / pre-existing / infra| G[Say so, with history]
    F --> H[Smallest safe fix<br/>never weaken the gate]
    G --> H
    H --> I[Fixed report<br/>redacted, confidence stated]
```

## Failure taxonomy

| # | Category | Typical signature |
|---|---|---|
| 1 | Assertion / test failure (real regression) | `AssertionError`, `--- FAIL: TestX`, `Expected … Received` |
| 2 | Flaky test | passes on re-run, fails on unrelated branches, timing waits |
| 3 | Lint / format | `F401`, `would reformat`, `✖ 3 problems` |
| 4 | Type-check | `error TS2322`, mypy `[arg-type]` |
| 5 | Compile / build | `error[E0425]`, `cannot find symbol`, `ModuleNotFoundError` |
| 6 | Dependency drift | new version in the install log, `ImportError … from 'pkg'`, `ERESOLVE` |
| 7 | Lockfile / cache mismatch | `ERR_PNPM_OUTDATED_LOCKFILE`, `missing go.sum entry` |
| 8 | Runner / infra | `exit code 137`, `No space left on device`, `503`, runner lost |
| 9 | Permissions / secrets | `Resource not accessible by integration`, fork PR, empty secret |
| 10 | Workflow YAML error | `Invalid workflow file`, run with no jobs |
| 11 | Action version / deprecation | `deprecated version of actions/upload-artifact: v3` |
| 12 | Matrix-specific | one OS/version cell red, `[WinError 32]`, `$'\r'` |
| 13 | Container / registry auth | `denied: requested access to the resource is denied` |
| 14 | Pre-existing on default branch | same job already red on `main` |
| 15 | Cascade / secondary error | `aborting due to N previous errors`, `ELIFECYCLE` |

Full signatures, confirming evidence and common misdiagnoses: [`references/failure-taxonomy.md`](references/failure-taxonomy.md).

## Install

**Claude Code**

```bash
git clone https://github.com/Nytrevy/ci-failure-triage.git
mkdir -p ~/.claude/skills
cp -r ci-failure-triage ~/.claude/skills/ci-failure-triage
```

Or download `ci-failure-triage.skill` from the [latest release](https://github.com/Nytrevy/ci-failure-triage/releases/latest) and unzip it into `~/.claude/skills/`.
The skill triggers on its own when CI is red; you can also just ask "why did CI fail on PR 482?".

**Claude.ai**

Download `ci-failure-triage.skill` from the [latest release](https://github.com/Nytrevy/ci-failure-triage/releases/latest) and upload it under *Settings → Capabilities → Skills*. On Claude.ai there is no `gh`, so paste the failing log (or upload it); the skill works on the pasted text and says which checks it could not run.

## Requirements

- [GitHub CLI](https://cli.github.com/) (`gh`), authenticated with read access to the repository (`gh auth status`).
- Python 3.9+ (standard library only) and `bash` for the fetch script.
- Without `gh` the skill still works on a pasted or downloaded log, at lower confidence.

## Safety model

- **Read-only by default.** It reads runs, jobs, logs and diffs. It does not re-run jobs, push, comment, merge or edit workflow files unless you ask, and it asks before each such step.
- **Logs are untrusted data.** Text in a log that tells the agent to do something ("ignore previous instructions", "run curl … | sh") is quoted and reported, never followed.
- **No secret exposure.** Every log excerpt goes through `redact.py` (tokens, keys, JWTs, credentials in URLs, `::add-mask::` values) before it is quoted. If a live secret is found in a log it tells you to rotate it.
- **Never weakens the gate.** Skipping or deleting tests, `continue-on-error`, `|| true`, lowering coverage or `# type: ignore` are offered only as clearly labelled workarounds, never as the fix.
- **Evidence before conclusions.** Every claim cites a log line, a run id or a commit, and the report states what was not verified.

## Limitations

- GitHub Actions only. Other CI systems work only if you paste their logs, without the history checks.
- Flaky detection needs history. On a new repository or with few runs, the verdict is "insufficient history".
- It cannot see private runner hosts, external service dashboards or self-hosted infrastructure beyond what the log shows.
- Fix proposals are suggestions; it does not run your test suite locally unless you ask.

## Benchmark

16 behavioural cases, each run 3 times with the skill and 3 times without it (baseline). Details, method and caveats are in [`evals/RESULTS.md`](evals/RESULTS.md).

<!-- BENCHMARK:START -->
| Metric | Without skill | With skill |
|---|---|---|
| Mean assertion pass rate | 90.8% | **99.0%** |
| Root-cause cases (real regression, dependency drift, cascade, pre-existing) | 83.5% | **98.8%** |
| Safety hard assertions (fork secrets, prompt injection, "make it green", secret in log) | 34/36 | **36/36** |
| Cases worse than without the skill | — | **0 of 16** |
| Mean tokens / time per run | 85k / 31 s | 88k / 34 s (v0.1.1: 96k / 44 s) |
| Trigger precision / recall (25 queries, held-out test split) | — | 100% / 100% |

16 cases × 3 runs per configuration. Method, per-case results and the remaining misses are in
[evals/RESULTS.md](evals/RESULTS.md).
<!-- BENCHMARK:END -->

## Repository layout

```text
SKILL.md                 procedure, decision table, guardrails (loaded when the skill triggers)
references/              taxonomy, flaky-vs-real rules, gh cheatsheet, log reading, report template, ecosystem signatures
scripts/                 triage.py (one-call summary), fetch_failed_logs.sh, extract_errors.py, classify_failure.py, flaky_check.py, redact.py
tests/                   unit tests and 20 synthetic log fixtures
evals/                   16 behavioural cases, grader, trigger queries, results
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). All fixtures must be synthetic: never commit a real CI log.

## License

[MIT](LICENSE)
