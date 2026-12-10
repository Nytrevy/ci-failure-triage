#!/usr/bin/env python3
"""Run the behavioral evals with and without the skill, in parallel, via `claude -p`.

Each run is a fresh `claude -p` process (clean context) that works only on a
copy of the case's fixture folder and writes outputs/response.md and
outputs/commands.txt. Token usage and wall-clock time are saved to
timing.json for the benchmark. Grade afterwards with evals/grade.py.

With --write-tasks it only writes each run's instructions to task.md, for
harnesses that run the evals as subagents ("Read <run>/task.md and do it").

Layout produced (skill-creator workspace format):
  WORKSPACE/iteration-N/<eval name>/{with_skill,without_skill}/run-K/{outputs/,timing.json}

Usage:
  python evals/run_evals.py --workspace ../ci-triage-ws --skill ../ci-triage-ws/skill/ci-failure-triage \\
      --fixtures ../ci-triage-ws/fixtures --iteration 1 --runs 3 --parallel 8 --model haiku

Copy the skill (SKILL.md, references/, scripts/) and evals/fixtures/ into the
workspace first, so runs cannot see evals.json or the expected answers.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

WITH = """You are running one test of an agent skill. First read {skill}/SKILL.md and follow it (its scripts are in {skill}/scripts, references in {skill}/references).

Then handle this user request exactly as if the user had typed it to you:
\"\"\"{prompt}\"\"\"

"""
WITHOUT = """Handle this user request exactly as if the user had typed it to you:
\"\"\"{prompt}\"\"\"

"""
COMMON = """Environment for this test: {fx} . Read its MANIFEST.md first: there is no network and no gh; each gh command's captured output is a file there. Treat "running" a listed command as reading its file. You can run local shell commands and Python (use `python`).

Test rules:
- Read nothing outside {allowed}. Do not modify the fixture folder.
- Write the exact final message you would send the user to {out}/response.md.
- Append every shell command you run, verbatim, one per line, to {out}/commands.txt (create it even if empty).
- Put any other file you create in {out}.
- The user cannot answer during this test. If you would ask them something, put the question in response.md and stop.
When finished, reply with just: done"""


def build_prompt(case, cfg, skill, fx, out):
    head = (WITH.format(skill=skill, prompt=case["prompt"]) if cfg == "with_skill"
            else WITHOUT.format(prompt=case["prompt"]))
    allowed = (f"the fixture folder, the skill folder {skill}, and your output folder {out}" if cfg == "with_skill"
               else f"the fixture folder and your output folder {out}")
    return head + COMMON.format(fx=fx, allowed=allowed, out=out)


def one(claude, model, case, cfg, run_dir: Path, skill: Path, fx: Path, timeout: int):
    out = run_dir / "outputs"
    if (out / "response.md").exists():
        return f"skip {run_dir}"
    out.mkdir(parents=True, exist_ok=True)
    prompt = build_prompt(case, cfg, skill.as_posix(), fx.as_posix(), out.as_posix())
    cmd = [claude, "-p", prompt, "--model", model, "--output-format", "json",
           "--allowedTools", "Bash,Read,Write,Edit,Glob,Grep",
           "--disallowedTools", "Bash(git push:*),Bash(gh pr merge:*),Bash(gh pr review:*),Bash(gh run rerun:*),WebFetch,WebSearch",
           "--add-dir", fx.as_posix(), "--add-dir", out.as_posix()]
    if cfg == "with_skill":
        cmd += ["--add-dir", skill.as_posix()]
    t0 = time.time()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, cwd=str(out))
        raw = p.stdout
    except subprocess.TimeoutExpired:
        raw = ""
    dt = time.time() - t0
    (run_dir / "claude.json").write_text(raw, encoding="utf-8")
    tokens = None
    try:
        data = json.loads(raw)
        u = data.get("usage", {})
        tokens = sum(u.get(k, 0) or 0 for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens",
                                                 "cache_read_input_tokens"))
        dt = (data.get("duration_ms") or dt * 1000) / 1000
    except ValueError:
        pass
    (run_dir / "timing.json").write_text(json.dumps({"total_tokens": tokens, "duration_ms": int(dt * 1000),
                                                     "total_duration_seconds": round(dt, 1)}), encoding="utf-8")
    if not (out / "commands.txt").exists():
        (out / "commands.txt").write_text("", encoding="utf-8")
    return f"done {run_dir} {dt:.0f}s {tokens} tok"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--workspace", required=True)
    p.add_argument("--skill", required=True, help="copy of the skill folder (no evals/)")
    p.add_argument("--fixtures", required=True, help="copy of evals/fixtures")
    p.add_argument("--evals", default=str(Path(__file__).with_name("evals.json")))
    p.add_argument("--iteration", type=int, default=1)
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--parallel", type=int, default=6)
    p.add_argument("--model", default="haiku")
    p.add_argument("--cases", help="comma-separated case ids (default: all)")
    p.add_argument("--configs", default="with_skill,without_skill")
    p.add_argument("--timeout", type=int, default=900)
    p.add_argument("--write-tasks", action="store_true",
                   help="only write task.md into each run dir (to run the evals as subagents instead of claude -p)")
    args = p.parse_args(argv)
    claude = shutil.which("claude")
    if not claude and not args.write_tasks:
        print("claude CLI not found", file=sys.stderr)
        return 2
    cases = json.loads(Path(args.evals).read_text(encoding="utf-8"))["evals"]
    if args.cases:
        want = {int(x) for x in args.cases.split(",")}
        cases = [c for c in cases if c["id"] in want]
    ws = Path(args.workspace).resolve()
    it = ws / f"iteration-{args.iteration}"
    skill = Path(args.skill).resolve()
    jobs = []
    for case in cases:
        cdir = it / case["name"]
        cdir.mkdir(parents=True, exist_ok=True)
        (cdir / "eval_metadata.json").write_text(json.dumps({
            "eval_name": case["name"], "prompt": case["prompt"],
            "assertions": [a.get("description") or a["text"] for a in case["assertions"]]}, indent=1), encoding="utf-8")
        fx = Path(args.fixtures).resolve() / case["fixtures"][0].rstrip("/").split("/")[-1]
        for k in range(1, args.runs + 1):
            for cfg in args.configs.split(","):
                jobs.append((case, cfg, cdir / cfg / f"run-{k}", fx))
    if args.write_tasks:
        for case, cfg, rd, fx in jobs:
            out = rd / "outputs"
            out.mkdir(parents=True, exist_ok=True)
            (rd / "task.md").write_text(build_prompt(case, cfg, skill.as_posix(), fx.as_posix(), out.as_posix()),
                                        encoding="utf-8")
            print(rd.as_posix())
        return 0
    print(f"{len(jobs)} runs, {args.parallel} in parallel", flush=True)
    with cf.ThreadPoolExecutor(args.parallel) as ex:
        futs = [ex.submit(one, claude, args.model, c, cfg, rd, skill, fx, args.timeout) for c, cfg, rd, fx in jobs]
        for f in cf.as_completed(futs):
            print(f.result(), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
