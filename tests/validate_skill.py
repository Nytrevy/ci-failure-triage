#!/usr/bin/env python3
"""Validate the skill package: frontmatter rules and links to bundled files.

Checks:
  * SKILL.md starts with YAML frontmatter holding `name` and `description`
  * name matches the folder name and is lowercase-hyphenated
  * description is 1..1024 characters and has no angle brackets
  * SKILL.md is under 400 lines
  * every references/... or scripts/... path mentioned in SKILL.md exists
  * every file in references/ and scripts/ is mentioned in SKILL.md (directly
    or through its folder)

Exit codes: 0 valid, 1 problems found, 2 usage error.
Usage: python tests/validate_skill.py [SKILL_DIR]
"""
from __future__ import annotations

import re
import sys
from pathlib import Path


def frontmatter(text: str) -> dict:
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not m:
        return {}
    out = {}
    for line in m.group(1).splitlines():
        if ":" in line and not line.startswith(" "):
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def validate(root: Path) -> list:
    problems = []
    skill = root / "SKILL.md"
    if not skill.exists():
        return ["SKILL.md not found"]
    text = skill.read_text(encoding="utf-8")
    fm = frontmatter(text)
    name, desc = fm.get("name", ""), fm.get("description", "")
    if not name:
        problems.append("frontmatter: missing name")
    elif not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
        problems.append(f"frontmatter: name '{name}' must be lowercase-hyphenated")
    elif name != root.resolve().name and root.resolve().name not in ("", "."):
        # CI checks out the repo under its repo name; allow a mismatch only if a package folder is not involved
        problems.append(f"frontmatter: name '{name}' does not match folder '{root.resolve().name}'")
    if not desc:
        problems.append("frontmatter: missing description")
    if len(desc) > 1024:
        problems.append(f"frontmatter: description is {len(desc)} chars (max 1024)")
    if "<" in desc or ">" in desc:
        problems.append("frontmatter: description contains angle brackets")
    n_lines = text.count("\n") + 1
    if n_lines >= 400:
        problems.append(f"SKILL.md has {n_lines} lines (keep under 400)")

    mentioned = set(re.findall(r"(?:references|scripts)/[\w./-]*[\w/]", text))
    for ref in sorted(mentioned):
        ref = ref.rstrip("/.")
        if "*" in ref or "<" in ref:
            continue
        if not (root / ref).exists():
            problems.append(f"SKILL.md links to missing path: {ref}")
    body = text
    for folder in ("references", "scripts"):
        for f in sorted((root / folder).rglob("*")):
            if not f.is_file() or f.suffix == ".pyc" or "__pycache__" in f.parts:
                continue
            rel = f.relative_to(root).as_posix()
            if rel in body or f.name in body or f.parent.relative_to(root).as_posix() + "/" in body:
                continue
            problems.append(f"{rel} is not referenced from SKILL.md")
    return problems


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    root = Path(argv[0] if argv else Path(__file__).resolve().parent.parent)
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2
    problems = validate(root)
    for p in problems:
        print(f"FAIL {p}")
    if not problems:
        print("OK skill package is valid")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
