#!/usr/bin/env python3
"""Guess the failure category of a CI error from its log text.

Input is either plain text (an excerpt of the log) or the JSON printed by
extract_errors.py, in which case the first error and its snippet are used.
Each of the 15 categories in references/failure-taxonomy.md has a set of
weighted signatures; the category with the highest score wins and the margin
over the runner-up sets the confidence.

Some categories cannot be seen in a single log. Pass what you learned
elsewhere as flags, and they outweigh text signatures:
  --flaky-evidence          flaky_check.py found same-SHA pass/fail flips
  --default-branch-failing  the same job is red on the default branch too
  --single-matrix-cell      only one OS/version cell of the matrix failed
  --secondary               this error is not the first one in the log

Output JSON: category, category_id, confidence (High|Medium|Low), matched
signatures, and alternatives. A guess is a starting point: confirm it with
the "How to confirm" column of the taxonomy.

Exit codes: 0 classified, 1 unknown (no signature matched), 2 usage/I-O error.

Examples:
  python extract_errors.py run.log > first.json
  python classify_failure.py first.json
  echo "No space left on device" | python classify_failure.py -
"""
from __future__ import annotations

import argparse
import json
import re
import sys

# id, slug, name, [(weight, regex)]
# weight 3 = specific to this category, 2 = strong hint, 1 = weak hint.
CATEGORIES = [
    (1, "assertion", "Assertion / test failure (real regression)", [
        (3, r"\bAssertionError\b|\bassert(?:ion)? failed\b|AssertionFailedError|\bassert_eq!|\bassert .+ (?:==|!=|in|is) "),
        (3, r"Expected:? .*\n?.*Received:?|expect\(.+\)\.(?:to|not)|Expected .+ but (?:got|was)"),
        (2, r"--- FAIL: Test|FAILED \S+::\S+|Tests? (?:run|failed):.*Fail(?:ures|ed): [1-9]|\b[1-9]\d* failed\b"),
        (1, r"^E {3}"),
    ]),
    (2, "flaky", "Flaky test (timing, ordering, shared state, network)", [
        (3, r"\bRERUN\b|passed on retry|succeeded after \d+ (?:re)?tr(?:y|ies)|\bflaky\b|Retry #\d+"),
        (1, r"(?i)\btimed? ?out\b.*(?:waiting|wait_for|sleep)|\brace condition\b"),
    ]),
    (3, "lint", "Lint / format failure", [
        (3, r"^\S+:\d+:\d+: (?:[A-Z]{1,3}\d{3,4}|SC\d{4})\b|^\s+\d+:\d+\s+error\s+.+\s+[\w@/-]+$"),
        (3, r"(?i)would reformat|\d+ files? would be reformatted|Code style issues found|"
            r"✖ \d+ problems? \(\d+ errors?|golangci-lint|gofmt -l|Diff in .*\.rs|"
            r"ruff (?:check|format)|flake8|eslint|prettier --check|clippy::"),
    ]),
    (4, "typecheck", "Type-check failure", [
        (3, r"error TS\d{4}:|\.py:\d+: error: .*\[[a-z-]+\]$|\(report\w+\)$|"
            r"is not assignable to type|Incompatible (?:types|return value)|Found \d+ errors? in \d+ files? \(checked"),
        (2, r"(?i)\bmypy\b|\bpyright\b|\btsc\b|type-?check"),
    ]),
    (5, "build", "Compile / build failure", [
        (3, r"error\[E\d{4}\]|cannot find symbol|COMPILATION ERROR|undefined reference to|"
            r"\.go:\d+:\d+: undefined: |fatal error: .+: No such file or directory|"
            r"error: could not compile|Module not found: Error: Can't resolve|ld returned \d+ exit status|"
            r"\bSyntaxError: |\bIndentationError: |Compilation failed|BUILD FAILED"),
        (3, r"\bModuleNotFoundError: No module named|Cannot find module '|\bImportError: No module named"),
    ]),
    (6, "dependency-drift", "Dependency drift (unpinned or yanked version)", [
        (3, r"ResolutionImpossible|Could not find a version that satisfies|No matching distribution found|"
            r"\byanked\b|\bERESOLVE\b|version solving failed|requires a different Python|"
            r"go: .* requires go >= |conflicting dependencies"),
        (2, r"ImportError: cannot import name '.+' from|AttributeError: module '.+' has no attribute|"
            r"has no exported member|is not a function|was removed in|DeprecationWarning:.*removed"),
        (1, r"(?i)Successfully installed .*-\d+\.\d+|Downloading \S+-\d+\.\d+|new (?:major )?version"),
    ]),
    (7, "lockfile-cache", "Lockfile / cache mismatch", [
        (3, r"ERR_PNPM_OUTDATED_LOCKFILE|frozen[- ]lockfile|package-lock\.json.*(?:in sync|out of sync)|"
            r"npm ci.*can only install|lockfile would have been modified|poetry\.lock.*(?:not consistent|"
            r"significant changes|out of date)|uv\.lock.*(?:needs to be updated|out of date)|"
            r"Cargo\.lock needs to be updated|updates to go\.mod needed|missing go\.sum entry|"
            r"\bEINTEGRITY\b|checksum mismatch|Integrity check failed|--locked was passed"),
        (1, r"(?i)cache (?:restored|hit)|restore-keys"),
    ]),
    (8, "infra", "Runner / infra (OOM, disk, timeout, registry 5xx, runner lost)", [
        (3, r"The runner has received a shutdown signal|lost communication with the server|"
            r"The hosted runner .* lost|No space left on device|\bENOSPC\b|^Killed$|exit code 137|"
            r"JavaScript heap out of memory|\bOOMKilled\b|\bMemoryError\b|"
            r"has exceeded the maximum execution time|The operation was canceled"),
        (3, r"\b50[234] (?:Service Unavailable|Bad Gateway|Gateway Time-?out)|HTTP (?:Error )?5\d\d|"
            r"returned (?:a )?50[0234]|status code 50[0234]|toomanyrequests|429 Too Many Requests"),
        (2, r"\bETIMEDOUT\b|\bECONNRESET\b|Connection reset by peer|Temporary failure in name resolution|"
            r"Could not resolve host|\bEAI_AGAIN\b"),
    ]),
    (9, "permissions-secrets", "Permissions / secrets (fork PR, GITHUB_TOKEN scope, missing secret)", [
        (3, r"Resource not accessible by integration|Bad credentials|Input required and not supplied: \S*(?:token|key|secret)|"
            r"Permission to .+ denied to github-actions\[bot\]|Unable to locate credentials|"
            r"Credentials could not be loaded|secrets? .*(?:is not set|is empty|not available|missing)"),
        (2, r"HttpError: 40[13]|40[13] (?:Forbidden|Unauthorized)|returned error: 40[13]\b|\bpermissions?:|"
            r"pull requests? from forks?|"
            r"(?i:(?:token|secret) (?:is )?(?:empty|blank))"),
    ]),
    (10, "workflow-yaml", "Workflow YAML error (syntax, bad uses:, invalid expression)", [
        (3, r"Invalid workflow file|The workflow is not valid|Unrecognized named-value|Unexpected value '|"
            r"Required property is missing|mapping values are not allowed|did not find expected key|"
            r"could not find expected ':'|Unrecognized function|Unexpected symbol|"
            r"Can't find 'action\.ya?ml'"),
    ]),
    (11, "action-deprecation", "Action version / deprecation (Node runtime, removed action)", [
        (3, r"Node\.?js \d+ actions are deprecated|uses a deprecated version of|"
            r"The `?(?:set-output|save-state|add-path|set-env)`? command is (?:deprecated|disabled)|"
            r"Unable to resolve action .*(?:repository or version not found|not found)|"
            r"actions/(?:upload|download)-artifact@v[123]\b"),
        (1, r"(?i)\bdeprecated\b|no longer supported|will be removed"),
    ]),
    (12, "matrix-specific", "Matrix-specific failure (single OS/version)", [
        (4, r"\[WinError \d+\]|is not recognized as an internal or external command|"
            r"UnicodeEncodeError: 'charmap'|\$'\\r': command not found|bad interpreter: .*\^M"),
        (1, r"windows-latest|macos-\d+|macos-latest|\bWindowsPath\b"),
    ]),
    (13, "container-registry", "Container / registry auth failure", [
        (3, r"denied: requested access to the resource is denied|unauthorized: authentication required|"
            r"pull access denied|manifest unknown|failed to fetch (?:anonymous|oauth) token|"
            r"Error response from daemon: (?:Get|Head) .*: unauthorized|"
            r"failed to (?:push|authorize)\b|Error: Cannot perform an interactive login"),
        (2, r"ERROR: failed to solve|\b401 Unauthorized\b|docker login|ghcr\.io|\.dkr\.ecr\."),
    ]),
    (14, "pre-existing", "Pre-existing failure on default branch", [
        (1, r"(?i)also fail(?:s|ing) on (?:main|master)|broken on (?:main|master)"),
    ]),
    (15, "cascade", "Cascade / secondary error (not the root cause)", [
        (1, r"error: aborting due to \d+ previous errors?|\d+ errors? generated|"
            r"make(?:\[\d+\])?: \*\*\* .*Error \d+|npm ERR! code ELIFECYCLE|ERROR: Command errored out|"
            r"Process completed with exit code \d+|subprocess-exited-with-error|"
            r"FAILURE: Build failed with an exception|Tests? failed\.?$|"
            r"^=+ (?:short test summary info|\d+ failed)"),
    ]),
]

FLAG_BOOST = 10
COMPILED = [(cid, slug, name, [(w, re.compile(rx, re.M)) for w, rx in sigs]) for cid, slug, name, sigs in CATEGORIES]
BY_SLUG = {slug: (cid, name) for cid, slug, name, _ in CATEGORIES}


def load_text(raw: str) -> str:
    """Accept plain text or extract_errors.py JSON."""
    s = raw.lstrip()
    if s.startswith("{"):
        try:
            data = json.loads(s)
        except ValueError:
            return raw
        fe = data.get("first_error") or {}
        parts = [fe.get("text", "")]
        parts += [ln.split(": ", 1)[-1] for ln in fe.get("snippet", [])]
        return "\n".join(p for p in parts if p)
    return raw


def score(text: str, flags: dict) -> list:
    results = []
    for cid, slug, name, sigs in COMPILED:
        total, matched = 0, []
        for w, rx in sigs:
            m = rx.search(text)
            if m:
                total += w
                matched.append(m.group(0)[:160])
        if flags.get(slug):
            total += FLAG_BOOST
            matched.append(f"--{flags[slug]} flag")
        if total:
            results.append({"category": slug, "category_id": cid, "name": name, "score": total, "matched": matched})
    # A cascade-only line is a pointer to the real error; a real signature beats it.
    results.sort(key=lambda r: (-r["score"], r["category"] == "cascade", r["category_id"]))
    return results


def confidence(results: list) -> str:
    top = results[0]["score"]
    second = results[1]["score"] if len(results) > 1 else 0
    if top < 2 or (second and second >= 0.75 * top):
        return "Low"
    if top >= 3 and second <= top / 3:
        return "High"
    return "Medium"


def classify(text: str, flags: dict) -> dict:
    results = score(text, flags)
    if not results:
        return {"category": "unknown", "category_id": None, "confidence": "Low", "matched": [], "alternatives": [],
                "advice": "No signature matched. Read the snippet around the first error and the taxonomy by hand."}
    top = results[0]
    return {
        "category": top["category"],
        "category_id": top["category_id"],
        "name": top["name"],
        "confidence": confidence(results),
        "score": top["score"],
        "matched": top["matched"],
        "alternatives": [{k: r[k] for k in ("category", "score", "matched")} for r in results[1:4]],
        "advice": "Confirm with the 'How to confirm' column of references/failure-taxonomy.md before reporting.",
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                epilog="Exit codes: 0 classified, 1 unknown, 2 usage/I-O error.")
    p.add_argument("input", help="text file or extract_errors.py JSON, or - for stdin")
    p.add_argument("--flaky-evidence", action="store_true", help="history shows same-SHA pass/fail flips")
    p.add_argument("--default-branch-failing", action="store_true", help="same job also fails on the default branch")
    p.add_argument("--single-matrix-cell", action="store_true", help="only one matrix cell failed")
    p.add_argument("--secondary", action="store_true", help="this is a later error, not the first one")
    args = p.parse_args(argv)
    try:
        if args.input == "-":
            raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        else:
            with open(args.input, "rb") as f:
                raw = f.read().decode("utf-8", errors="replace")
    except OSError as e:
        print(f"classify_failure.py: cannot read {args.input}: {e}", file=sys.stderr)
        return 2
    flags = {}
    if args.flaky_evidence:
        flags["flaky"] = "flaky-evidence"
    if args.default_branch_failing:
        flags["pre-existing"] = "default-branch-failing"
    if args.single_matrix_cell:
        flags["matrix-specific"] = "single-matrix-cell"
    if args.secondary:
        flags["cascade"] = "secondary"
    result = classify(load_text(raw), flags)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["category"] == "unknown" else 0


if __name__ == "__main__":
    sys.exit(main())
