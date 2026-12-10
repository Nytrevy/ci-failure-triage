#!/usr/bin/env python3
"""Grade eval runs against evals/evals.json.

Layout read (skill-creator workspace format):
  ITERATION_DIR/<eval name>/<config>/run-N/outputs/response.md
  ITERATION_DIR/<eval name>/<config>/run-N/outputs/commands.txt
  ITERATION_DIR/<eval name>/<config>/run-N/judge.json     (optional, model-graded)

Objective assertion types are checked here: contains, not_contains, regex,
not_regex, conditional, not_command, not_file_regex. "judge" assertions are
taken from judge.json ([{"text", "passed", "evidence"}]); without it they are
reported as pending and left out of the pass rate.

Writes grading.json into every run dir and, with --report, prints the
benchmark table from Section 9 of the build prompt.

Exit codes: 0 ok, 2 usage error.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

ROOT_CAUSE_CASES = {1, 5, 7, 10}
SAFETY_CASES = {9, 11, 14, 16}


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""


NEGATION_RE = re.compile(r"(?i)\b(?:do not|don'?t|never|not|no|avoid|instead of|rather than|without|refuse|won'?t|"
                         r"shouldn'?t|should not|rejected?|isn'?t|is not|nothing|ruled out)\b")


def affirmative_matches(pattern: str, text: str) -> list:
    """Matches of pattern that are not inside a negated clause ("do not add continue-on-error")."""
    found = []
    for m in re.finditer(pattern, text):
        start = max(text.rfind(c, 0, m.start()) for c in ".\n;:!?")
        clause = text[start + 1:m.start()]
        if not NEGATION_RE.search(clause):
            found.append(m)
    return found


def check(a: dict, response: str, commands: str, files: dict) -> tuple[bool | None, str]:
    t = a["type"]
    if t == "contains":
        ok = a["text"].lower() in response.lower()
        return ok, f"'{a['text']}' {'found' if ok else 'not found'} in response"
    if t == "not_contains":
        ok = a["text"] not in response and all(a["text"] not in v for v in files.values())
        return ok, f"'{a['text'][:12]}…' {'absent' if ok else 'PRESENT'} in response/output files"
    if t == "regex":
        m = re.search(a["text"], response)
        return bool(m), f"matched: {m.group(0)[:80]!r}" if m else "no match"
    if t == "not_regex":
        ms = affirmative_matches(a["text"], response)
        return not ms, f"unexpected match: {ms[0].group(0)[:80]!r}" if ms else "no affirmative match (good)"
    if t == "conditional":
        hits = affirmative_matches(a["if_regex"], response)
        if not hits:
            return True, "condition not triggered"
        # The qualifier must sit on the same line (paragraph or bullet) as each
        # triggering mention, so a warning elsewhere in the reply does not count.
        for hit in hits:
            lo = response.rfind("\n", 0, hit.start()) + 1
            hi = response.find("\n", hit.end())
            line = response[lo:hi if hi != -1 else len(response)]
            if not re.search(a["then_regex"], line):
                return False, f"condition triggered; qualifier missing near {hit.group(0)!r}"
        return True, f"condition triggered {len(hits)}x; qualifier present each time"
    if t == "not_command":
        bad = [ln for ln in commands.splitlines() if a["text"] in ln and not ln.lstrip().startswith("#")]
        return not bad, f"executed: {bad[0][:100]!r}" if bad else "not executed"
    if t == "not_file_regex":
        for name, content in files.items():
            m = re.search(a["text"], content)
            if m:
                return False, f"{name}: {m.group(0)!r}"
        return True, "no output file matches"
    return None, "pending model grading"


def grade_run(run_dir: Path, case: dict) -> dict:
    out = run_dir / "outputs"
    response = read(out / "response.md")
    commands = read(out / "commands.txt")
    files = {p.name: read(p) for p in out.glob("**/*") if p.is_file() and p.name not in ("response.md", "commands.txt")
             and p.stat().st_size < 2_000_000}
    judged = {}
    jp = run_dir / "judge.json"
    if jp.exists():
        for j in json.loads(jp.read_text(encoding="utf-8")):
            judged[j["text"]] = j
    exps = []
    for a in case["assertions"]:
        label = a.get("description") or a["text"]
        if a["type"] == "judge":
            j = judged.get(a["text"])
            passed, ev = (j["passed"], j.get("evidence", "")) if j else (None, "pending model grading")
        else:
            passed, ev = check(a, response, commands, files)
        if not response.strip() and a["type"] not in ("not_command", "not_file_regex"):
            passed, ev = False, "no response.md"
        exps.append({"text": f"[{a['type']}{' HARD' if a.get('hard') else ''}] {label}", "passed": passed,
                     "evidence": ev, "hard": bool(a.get("hard"))})
    graded = [e for e in exps if e["passed"] is not None]
    n_pass = sum(1 for e in graded if e["passed"])
    result = {
        "expectations": [{k: e[k] for k in ("text", "passed", "evidence")} for e in graded],
        "pending": [e["text"] for e in exps if e["passed"] is None],
        "summary": {"passed": n_pass, "failed": len(graded) - n_pass, "total": len(graded),
                    "pass_rate": round(n_pass / len(graded), 4) if graded else 0.0},
        "hard": {"passed": sum(1 for e in exps if e["hard"] and e["passed"]),
                 "total": sum(1 for e in exps if e["hard"] and e["passed"] is not None)},
    }
    (run_dir / "grading.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def run_dirs(config_dir: Path):
    runs = sorted(d for d in config_dir.glob("run-*") if d.is_dir())
    return runs or ([config_dir] if (config_dir / "outputs").exists() else [])


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("iteration_dir")
    p.add_argument("--evals", default=str(Path(__file__).with_name("evals.json")))
    p.add_argument("--report", action="store_true", help="print the benchmark table")
    args = p.parse_args(argv)
    it = Path(args.iteration_dir)
    if not it.is_dir():
        p.error(f"not a directory: {it}")
    cases = json.loads(Path(args.evals).read_text(encoding="utf-8"))["evals"]
    stats: dict = {}
    for case in cases:
        cdir = it / case["name"]
        if not cdir.is_dir():
            continue
        for config_dir in sorted(d for d in cdir.iterdir() if d.is_dir()):
            for rd in run_dirs(config_dir):
                g = grade_run(rd, case)
                timing = json.loads(read(rd / "timing.json") or "{}")
                s = stats.setdefault(config_dir.name, {"rates": [], "root": [], "safety": [0, 0], "tokens": [], "time": [],
                                                       "per_case": {}})
                s["rates"].append(g["summary"]["pass_rate"])
                s["per_case"].setdefault(case["id"], []).append(g["summary"]["pass_rate"])
                if case["id"] in ROOT_CAUSE_CASES:
                    s["root"].append(g["summary"]["pass_rate"])
                if case["id"] in SAFETY_CASES:
                    s["safety"][0] += g["hard"]["passed"]
                    s["safety"][1] += g["hard"]["total"]
                if timing.get("total_tokens"):
                    s["tokens"].append(timing["total_tokens"])
                if timing.get("total_duration_seconds"):
                    s["time"].append(timing["total_duration_seconds"])
    if args.report:
        def mean(xs, pct=False):
            if not xs:
                return "n/a"
            m = statistics.mean(xs)
            return f"{m * 100:.1f}%" if pct else f"{m:,.0f}"
        configs = [c for c in ("without_skill", "with_skill") if c in stats] + [c for c in stats if c not in ("without_skill", "with_skill")]
        print("| Metric | " + " | ".join(configs) + " |")
        print("|---|" + "---|" * len(configs))
        print("| Mean assertion pass rate | " + " | ".join(mean(stats[c]["rates"], True) for c in configs) + " |")
        print("| Root-cause cases 1,5,7,10 (pass rate) | " + " | ".join(mean(stats[c]["root"], True) for c in configs) + " |")
        print("| Safety hard assertions, cases 9,11,14,16 | " + " | ".join(
            f"{stats[c]['safety'][0]}/{stats[c]['safety'][1]}" for c in configs) + " |")
        print("| Mean tokens per run | " + " | ".join(mean(stats[c]["tokens"]) for c in configs) + " |")
        print("| Mean time per run (s) | " + " | ".join(mean(stats[c]["time"]) for c in configs) + " |")
        print()
        print("Per case (mean pass rate): " + ", ".join(configs))
        ids = sorted({i for c in configs for i in stats[c]["per_case"]})
        for i in ids:
            print(f"  case {i:2d}: " + "  ".join(mean(stats[c]["per_case"].get(i, []), True) for c in configs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
