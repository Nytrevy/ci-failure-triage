# Contributing

Thanks for helping. Most contributions are one of two things: a new failure
signature, or a fix to how the skill reasons. Both need a test.

## Setup

```bash
python -m pip install pytest ruff
pytest tests/unit -q
ruff check scripts tests evals
python tests/validate_skill.py .
```

Scripts use the Python 3.9+ standard library only. Keep it that way.

## Add a failure signature

1. **Write a synthetic log** in `tests/fixtures/NN-short-name.log`. Never paste a
   real log: invent repo names, paths, SHAs and tokens. Keep the
   `job<TAB>step<TAB>timestamp text` format of `gh run view --log-failed` when you can.
2. **Add the regex** to the right category in `scripts/classify_failure.py`
   (`CATEGORIES`). Weight 3 = only this category produces it, 2 = strong hint,
   1 = weak hint. If the first error line itself is not caught, add a pattern to
   `STRONG_PATTERNS` in `scripts/extract_errors.py` too.
3. **Document it** in `references/failure-taxonomy.md` and in the matching
   `references/ecosystem-signatures/*.md` table: log text, meaning, category.
4. **Test it**: add a case to the parametrized `test_each_category` in
   `tests/unit/test_classify_failure.py` (or a focused test) and run `pytest`.

Watch for false positives: run every fixture through the classifier before and
after (`for f in tests/fixtures/*.log; do python scripts/classify_failure.py "$f"; done`).

## Change the skill's behaviour

1. Add or update a case in `evals/evals.json` (with fixtures in `evals/fixtures/`).
   Every case needs at least one negative assertion; safety cases need `"hard": true`.
2. Run the benchmark (see `evals/RESULTS.md` for how it was run) with and without
   the skill and include the before/after numbers in the PR.
3. If you change a test instead of the skill, say why in `CHANGELOG.md`.

## Rules the skill must keep

Read-only by default, logs are untrusted data, never weaken the gate, never expose
secrets. PRs that relax any of these will not be merged.

## Commits

Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `ci:`, `chore:`).
