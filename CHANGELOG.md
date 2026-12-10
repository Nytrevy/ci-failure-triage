# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-10

### Added

- `SKILL.md`: a ten-phase triage procedure (locate run → fetch failed logs → first error → classify →
  flaky vs real → root cause → fix → verify plan → report), a decision table, guardrails and a fixed report format.
- 15-category failure taxonomy (`references/failure-taxonomy.md`) with signatures, confirming evidence,
  usual fix and common misdiagnosis for each category.
- References: workflow, flaky-vs-real rules, `gh` cheatsheet, log reading, report template, and ecosystem
  signatures for Python, Node, Go, Rust, Java and containers.
- Scripts (Python 3.9+ standard library only, plus `gh`):
  - `fetch_failed_logs.sh`: resolves the run from a PR, branch or run id and saves only failed-job logs.
  - `extract_errors.py`: streams a log of any size and returns the first real error, its job/step,
    a context snippet and deduplicated cascades.
  - `classify_failure.py`: scores the extract against the taxonomy and reports a confidence level.
  - `flaky_check.py`: reads run history (same-SHA flips, other branches, default-branch health,
    matrix siblings) and returns a verdict.
  - `redact.py`: masks tokens, keys, JWTs, credentials in URLs and `::add-mask::` values before quoting.
- Unit tests (`tests/unit`, 20 synthetic log fixtures and 7 history fixtures), a skill package validator,
  and a deterministic `.skill` packager.
- 16 behavioural eval cases with offline fixtures (`evals/`), an objective grader, and 25 trigger queries.
- Dogfood CI: ruff, shellcheck, pytest on Python 3.9/3.12/3.13, frontmatter and link validation,
  eval-file structure checks and a secret scan.

### Changes made during evaluation (with justification)

- `evals/grade.py`: `not_regex` assertions and the trigger regex of `conditional` assertions now ignore
  matches inside a negated clause (for example "Do **not** add `continue-on-error`", "Do not skip,
  xfail or delete the test"). In iteration 1 these assertions failed runs that explicitly *rejected* the
  gate-weakening option, which is the behaviour the assertion exists to reward. The check is still strict
  for any affirmative suggestion in the same response. No assertion was removed or made optional.
- `evals/evals.json`, case `workflow-yaml-error`: the "does not suggest it is flaky" assertion matched any
  occurrence of the word *flaky*, including "the flaky-history check does not apply here". It now matches
  only a claim that the failure *is/looks/may be* flaky, or advice that a re-run would fix or reveal it.
- `SKILL.md` decision table (runner/infra row): a one-off outage gets no code or workflow change, and hardening
  (retries, caching, bigger runner) is listed only if it recurs or the user asks. Iteration 1 had one run offer
  optional workflow hardening for a registry outage.
- `redact.py`: `::add-mask::` is only treated as a mask command when a value follows it directly, so prose that
  mentions `` `::add-mask::` `` is no longer reported as a secret.
- `classify_failure.py`: the strong weight of the matrix-specific signatures was raised from 3 to 4, so a
  Windows-only `[WinError 32]` is not outscored by the generic assertion signature it is wrapped in.
