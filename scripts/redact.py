#!/usr/bin/env python3
"""Mask secrets in text before it is quoted anywhere.

Covers GitHub tokens (ghp_, gho_, ghu_, ghs_, ghr_, github_pat_), AWS access
key IDs and secret keys, Slack tokens and webhooks, JWTs, PEM private-key
blocks, Authorization headers, generic "password=/token:/api_key=" values, and
any value a workflow registered with ::add-mask:: (every later occurrence of
that value is masked too).

The output is idempotent (redacting twice gives the same text) and leaves
40-character commit SHAs and other plain hex alone.

Exit codes: 0 success (or, with --check, nothing found); 1 with --check when
at least one secret was found; 2 usage or I/O error.

Examples:
  python redact.py excerpt.txt > excerpt.safe.txt
  python extract_errors.py run.log | python redact.py -
  python redact.py --check some/file.log   # CI / pre-publish secret scan
"""
from __future__ import annotations

import argparse
import json
import re
import sys

MARK = "[REDACTED:{}]"
NOT_ALREADY = r"(?!\[REDACTED)"

PATTERNS = [
    ("private-key", re.compile(
        r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----.*?(?:-----END (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----|\Z)",
        re.S)),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,255}|github_pat_[A-Za-z0-9_]{22,255})\b")),
    ("aws-access-key-id", re.compile(r"\b(?:AKIA|ASIA|ABIA|ACCA)[0-9A-Z]{16}\b")),
    ("aws-secret-key", re.compile(
        r"(?i)(aws_?secret_?(?:access_?)?key\s*[:=]\s*[\"']?)" + NOT_ALREADY + r"[A-Za-z0-9/+=]{40}\b")),
    ("slack-token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}\b")),
    ("slack-webhook", re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9/_-]+")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
    ("authorization-header", re.compile(
        r"(?i)(\bauthorization\s*[:=]\s*(?:bearer|basic|token|bot)?\s*)" + NOT_ALREADY + r"[^\s\"',]{6,}")),
    ("url-credentials", re.compile(r"(?i)(\b[a-z][a-z0-9+.-]*://[^\s:/@]+:)" + NOT_ALREADY + r"[^\s@/]{3,}(?=@)")),
    ("generic-secret", re.compile(
        r"(?i)((?<![A-Za-z0-9])(?:password|passwd|pwd|secret|api[_-]?key|apikey|access[_-]?token|auth[_-]?token|client[_-]?secret|private[_-]?token)"
        r"[\"']?\s*[:=]\s*[\"']?)" + NOT_ALREADY + r"(?!\*{3})[^\s\"',;]{8,}")),
]
ADD_MASK_RE = re.compile(r"::add-mask::(?![`\s])(.+?)\s*$", re.M)


class Redactor:
    def __init__(self):
        self.masked_values: set = set()
        self.counts: dict = {}

    def _bump(self, kind: str, n: int = 1):
        self.counts[kind] = self.counts.get(kind, 0) + n

    def redact(self, text: str) -> str:
        # 1. Values registered with ::add-mask:: are masked everywhere.
        for m in ADD_MASK_RE.finditer(text):
            v = m.group(1)
            if v and not v.startswith("[REDACTED") and len(v) >= 3:
                self.masked_values.add(v)
        for v in sorted(self.masked_values, key=len, reverse=True):
            n = text.count(v)
            if n:
                text = text.replace(v, MARK.format("add-mask"))
                self._bump("add-mask", n)
        # 2. Known secret shapes.
        for kind, rx in PATTERNS:
            def sub(m, kind=kind, rx=rx):
                self._bump(kind)
                # keep a leading label group ("Authorization: Bearer ") if the pattern has one
                prefix = m.group(1) if rx.groups >= 1 and m.lastindex else ""
                return prefix + MARK.format(kind)
            text = rx.sub(sub, text)
        return text


def redact_text(text: str) -> str:
    return Redactor().redact(text)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                epilog="Exit codes: 0 ok, 1 secrets found (--check only), 2 usage/I-O error.")
    p.add_argument("path", help="file to redact, or - for stdin")
    p.add_argument("--check", action="store_true", help="do not print text; exit 1 if any secret is found")
    p.add_argument("--summary", action="store_true", help="print a JSON count of what was masked to stderr")
    args = p.parse_args(argv)
    try:
        if args.path == "-":
            text = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        else:
            with open(args.path, "rb") as f:
                text = f.read().decode("utf-8", errors="replace")
    except OSError as e:
        print(f"redact.py: cannot read {args.path}: {e}", file=sys.stderr)
        return 2
    r = Redactor()
    out = r.redact(text)
    if args.summary or args.check:
        print(json.dumps({"path": args.path, "redactions": r.counts}), file=sys.stderr)
    if args.check:
        return 1 if r.counts else 0
    sys.stdout.buffer.write(out.encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
