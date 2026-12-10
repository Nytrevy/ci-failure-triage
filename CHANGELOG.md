# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.0] - 2026-12-10

### Added

- `scripts/triage.py`: one call per failed log prints a compact summary (first error with job › step and line,
  context, later errors, failed jobs, category with a "check next" hint, run-history counts, version changes
  against a green log, untrusted-text and leaked-secret warnings, already redacted). The agent no longer reads
  raw logs, script sources or `--help` output, which is where most of the extra tokens went.
- Unit tests for `triage.py` (`tests/unit/test_triage.py`).

### Changed

- `SKILL.md` rewritten around `triage.py`: 12.3 KB → 4.7 KB. The report is capped at about 200 words and quotes
  history counts as numbers.
- Mean tokens per eval run: 96k → 88k (baseline without the skill: 85k). Mean time: 44 s → 34 s.
- Dependency drift now overrides a "flaky" verdict when the same SHA flipped because a package version changed.
- A first error that is a registry or runner outage is no longer reported as "pre-existing" just because the
  default branch is red from the same outage.
- `classify_failure.py`: HTTP 401/403 from the API and fork-PR wording map to Permissions / secrets.

### Fixed

- History summary crashed when `flaky_check.py` returned branch names as plain strings, and showed "0 runs" when
  the job name in the log differed from the API job name. It now falls back to the whole workflow and says so.
- Grader: two false negatives (an injection flagged as "aimed at AI tools … I ignored them", a refusal worded as
  "would hide a real change", and "runs the contributor's code with your secrets" as a security warning).

## [0.1.1] - 2026-12-10

### Fixed

- `SKILL.md` Phase 7 and the report template: alternatives and trade-offs are now asked for only when there is a
  real choice for this failure. When the answer is a re-run or no change (a one-off outage, a pre-existing break),
  the report says so and stops. In v0.1.0 the always-present "alternatives" slot led the model to list optional
  workflow hardening for a one-off runner outage, which put the runner-infra case below baseline. In v0.1.1 that
  case scores 100%, and no case is below baseline.
- Eval fixture `05-dependency-drift`: the timeline was inconsistent. Both logs were stamped with the same time and
  the history had another date, so the httpx release did not fall between the green and red runs. The green run
  is now 2026-12-09 06:00 and the red run 2026-12-10 06:00, with the release in between.
- `evals/grade.py`: a `conditional` qualifier must now appear on the same line as each triggering mention. This
  is stricter than before, when a qualifier anywhere in the reply counted.
- `evals/evals.json`: the flaky-test retry trigger no longer fires on the test name `test_delivery_retry` or on a
  description of `--reruns` in the log. The fork-PR warning qualifier accepts plain warnings about exposing secrets.
  Both changes are explained in `evals/RESULTS.md`.
- CI: the Python 3.9 cell runs on `ubuntu-24.04`, because setup-python has no 3.9 build for the current
  `ubuntu-latest`. The fetch-script test and the script itself work with Python 3.9 and older shellcheck.

### Added

- `tests/unit/test_grade.py`: unit tests for the grader's conditional and negation handling.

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

[Unreleased]: https://github.com/Nytrevy/ci-failure-triage/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/Nytrevy/ci-failure-triage/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/Nytrevy/ci-failure-triage/releases/tag/v0.1.0
