#!/usr/bin/env python3
"""Find the first causal error in a GitHub Actions log.

Reads a log (a file, or stdin with "-"), strips ANSI colour codes and the
timestamps GitHub prepends to every line, and scans it once, in a stream, so
logs of tens of megabytes never have to fit in memory or in a context window.

It reports, as JSON:
  * first_error   - the earliest high-signal error line, with job, step,
                    line number and a +/- N line snippet around it
  * cascades      - later error lines, which are usually consequences of the
                    first one (deduplicated, capped)
  * first_error_by_job - the first error of every job, when the log comes from
                    `gh run view --log-failed` (lines carry job/step columns)
  * exit_code_lines - "Process completed with exit code N" lines
  * total_lines, error_count

Exit codes: 0 an error was found, 1 the log has no recognisable error,
2 usage or I/O error.

Examples:
  gh run view 123 --log-failed > run.log
  python extract_errors.py run.log
  python extract_errors.py run.log --context 20 --redact
  cat run.log | python extract_errors.py -
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import deque

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]")
TS_RE = re.compile(r"^﻿?\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z ?")
GROUP_RE = re.compile(r"^##\[group\](.*)")

# (name, regex). Order does not matter: the earliest matching *line* wins.
# Strong patterns name a concrete failure. The weak ones only say "something
# failed" and are used as a fallback when nothing strong is present.
STRONG_PATTERNS = [
    ("gh-error-annotation", r"^##\[error\](?!Process completed with exit code)"),
    ("python-traceback", r"^Traceback \(most recent call last\):"),
    ("panic", r"^panic: |thread '[^']*' panicked at"),
    ("pytest-failed", r"(?:^|\s)FAILED(?:\s|$)|^_{5,} \S.* _{5,}$|^E {3}\S"),
    ("pytest-error", r"^ERROR (?:collecting )?\S+|^_{5,} ERROR collecting"),
    ("go-test-fail", r"^\s*--- FAIL: |^FAIL\t"),
    ("jest-fail", r"^\s*FAIL |^\s*● .+ › |^\s*× |^\s*✕ "),
    ("compiler-error", r"(?<![-\w])error(?:\[E\d{4}\]| TS\d{3,5})?: "),
    ("generic-error", r"(?<![-\w])(?:Error|ERROR|FATAL|Fatal error|fatal): "),
    ("npm-error", r"^npm ERR! |ERR_PNPM_\w+|^error Command failed"),
    ("maven-gradle", r"^\[ERROR\] |^BUILD FAILURE|^FAILURE: Build failed|^\* What went wrong:"),
    ("java-exception", r"^(?:Exception in thread|Caused by: )|^\S+(?:Exception|Error): "),
    ("lint-code", r"^\S+:\d+:\d+: [A-Z]{1,3}\d{3,4}\b|^\s+\d+:\d+\s+error\s"),
    ("infra", r"No space left on device|The runner has received a shutdown signal|"
              r"lost communication with the server|^Killed$|exit code 137|"
              r"JavaScript heap out of memory|has exceeded the maximum execution time"),
    ("workflow-invalid", r"Invalid workflow file|The workflow is not valid"),
]
WEAK_PATTERNS = [
    ("exit-code", r"^##\[error\]Process completed with exit code \d+|"
                  r"Process completed with exit code [1-9]\d*"),
    ("make-error", r"^make(?:\[\d+\])?: \*\*\* .*Error \d+"),
]

STRONG_RE = re.compile("|".join(f"(?P<{n.replace('-', '_')}>{p})" for n, p in STRONG_PATTERNS))
WEAK_RE = re.compile("|".join(f"(?P<{n.replace('-', '_')}>{p})" for n, p in WEAK_PATTERNS))
# Lines that look like errors but almost never are the cause.
NOISE_RE = re.compile(
    r"^##\[(?:debug|warning|notice)\]|^::(?:debug|warning|notice)|"
    r"(?:^|\s)0 (?:errors?|failed)\b|continue-on-error|"
    r"^\s*(?:shell|env|with):|^\s*echo |--fail-on-error"
)
EXIT_CODE_RE = re.compile(r"Process completed with exit code (\d+)")
# Cheap prefilter: almost every log line is noise, and plain substring checks
# are far faster than the big alternation above. Only lines that pass it are
# run through the regexes (keeps a 50 MB log well under 5 seconds).
KEYWORDS = ("error", "fail", "panic", "traceback", "exception", "killed", "exit code", "no space left",
            "shutdown signal", "lost communication", "out of memory", "maximum execution", "workflow",
            "fatal", "err!", "caused by", "what went wrong", "\u25cf", "\u00d7", "\u2715")
PREFIXES = ("E ", "##[error]", "FAIL", "panic", "thread '")
LINT_HINT_RE = re.compile(r"\S+:\d+:\d+: [A-Z]")
DIGITS_RE = re.compile(r"\d+")

MAX_TEXT = 500


def clean(raw: str) -> tuple[str | None, str | None, str]:
    """Return (job, step, text) for one raw log line."""
    job = step = None
    line = raw.rstrip("\r\n")
    if "\t" in line:
        parts = line.split("\t", 2)
        if len(parts) == 3 and TS_RE.match(parts[2]):
            job, step, line = parts
    if "\x1b" in line:
        line = ANSI_RE.sub("", line)
    m = TS_RE.match(line)
    if m:
        line = line[m.end():]
    return job, step, line.rstrip("\r")


def might_be_error(text: str) -> bool:
    if text.startswith(PREFIXES):
        return True
    low = text.lower()
    for k in KEYWORDS:
        if k in low:
            return True
    return LINT_HINT_RE.match(text) is not None


def classify_line(text: str) -> tuple[str | None, bool]:
    """Return (pattern_name, is_strong) or (None, False)."""
    if not text or not might_be_error(text) or NOISE_RE.search(text):
        return None, False
    m = STRONG_RE.search(text)
    if m:
        return m.lastgroup.replace("_", "-"), True
    m = WEAK_RE.search(text)
    if m:
        return m.lastgroup.replace("_", "-"), False
    return None, False


def _redactor(enabled: bool):
    if not enabled:
        return lambda s: s
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import redact  # noqa: E402  (sibling script)

    r = redact.Redactor()
    return r.redact


def extract(stream, context: int = 40, max_cascades: int = 30, redact_fn=None) -> dict:
    redact_fn = redact_fn or (lambda s: s)
    before: deque = deque(maxlen=context)
    first: dict | None = None
    first_weak: dict | None = None
    after_needed = 0
    cascades: list = []
    seen_cascades: set = set()
    by_job: dict = {}
    exit_lines: list = []
    error_count = 0
    current_step = None
    lineno = 0

    for raw in stream:
        lineno += 1
        job, step, text = clean(raw)
        g = GROUP_RE.match(text)
        if g:
            current_step = g.group(1).strip()[:120]
        step_name = step or current_step

        if after_needed and first is not None:
            first["snippet"].append(f"{lineno}: {redact_fn(text)[:MAX_TEXT]}")
            first["snippet_end"] = lineno
            after_needed -= 1

        name, strong = classify_line(text)
        ec = EXIT_CODE_RE.search(text) if name else None
        if ec and int(ec.group(1)) != 0 and len(exit_lines) < 50:
            exit_lines.append({"line": lineno, "job": job, "step": step_name, "exit_code": int(ec.group(1))})

        if name:
            error_count += 1
            entry = {
                "line": lineno,
                "job": job,
                "step": step_name,
                "pattern": name,
                "text": redact_fn(text.strip())[:MAX_TEXT],
            }
            if strong:
                if job is not None and job not in by_job:
                    by_job[job] = {k: entry[k] for k in ("line", "step", "pattern", "text")}
                if first is None:
                    first = dict(entry)
                    first["snippet_start"] = before[0][0] if before else lineno
                    first["snippet"] = [f"{n}: {redact_fn(t)[:MAX_TEXT]}" for n, t in before]
                    first["snippet"].append(f"{lineno}: {redact_fn(text)[:MAX_TEXT]}")
                    first["snippet_end"] = lineno
                    after_needed = context
                else:
                    key = DIGITS_RE.sub("#", text.strip())[:200]
                    if key not in seen_cascades and len(cascades) < max_cascades:
                        seen_cascades.add(key)
                        entry["same_step_as_first"] = entry["step"] == first.get("step")
                        cascades.append(entry)
            elif first_weak is None:
                first_weak = dict(entry)
        before.append((lineno, text))

    result_first = first
    if result_first is None and first_weak is not None:
        result_first = dict(first_weak)
        result_first["note"] = ("Only a generic exit-code line was found. The real error is "
                                "probably above it, or the step printed nothing useful.")
    return {
        "first_error": result_first,
        "cascades": cascades,
        "cascade_count": max(0, error_count - (1 if result_first else 0)),
        "first_error_by_job": by_job,
        "exit_code_lines": exit_lines,
        "total_lines": lineno,
        "error_count": error_count,
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        epilog="Exit codes: 0 error found, 1 no error found, 2 usage/I-O error.",
    )
    p.add_argument("log", help="path to a log file, or - for stdin")
    p.add_argument("--context", type=int, default=40, help="lines of context around the first error (default 40)")
    p.add_argument("--max-cascades", type=int, default=30, help="max later errors to list (default 30)")
    p.add_argument("--redact", action="store_true", help="mask secrets in every quoted line (uses redact.py)")
    p.add_argument("--compact", action="store_true", help="print compact JSON on one line")
    args = p.parse_args(argv)
    if args.context < 0 or args.max_cascades < 0:
        p.error("--context and --max-cascades must be >= 0")

    try:
        if args.log == "-":
            stream = open(sys.stdin.fileno(), encoding="utf-8", errors="replace", newline=None, closefd=False)
        else:
            stream = open(args.log, encoding="utf-8-sig", errors="replace", newline=None)
    except OSError as e:
        print(json.dumps({"error": f"cannot read log: {e}"}), file=sys.stderr)
        return 2
    with stream:
        result = extract(stream, args.context, args.max_cascades, _redactor(args.redact))
    out = json.dumps(result, ensure_ascii=False, indent=None if args.compact else 2)
    sys.stdout.reconfigure(encoding="utf-8")
    print(out)
    return 0 if result["first_error"] else 1


if __name__ == "__main__":
    sys.exit(main())
