#!/usr/bin/env python3
"""Build ci-failure-triage.skill: a zip with the skill folder at its root.

Includes SKILL.md, README.md, LICENSE, CHANGELOG.md, CONTRIBUTING.md,
references/ and scripts/. Leaves out tests/, evals/, .github/, .git/ and caches.

Usage: python tests/package_skill.py [--out DIR]     (default: dist/)
Exit codes: 0 ok, 2 usage error.
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "ci-failure-triage"
INCLUDE = ["SKILL.md", "README.md", "LICENSE", "CHANGELOG.md", "CONTRIBUTING.md", "references", "scripts"]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--out", default=str(ROOT / "dist"))
    args = p.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{NAME}.skill"
    count = 0
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for item in INCLUDE:
            path = ROOT / item
            files = [path] if path.is_file() else sorted(f for f in path.rglob("*") if f.is_file())
            for f in files:
                if "__pycache__" in f.parts or f.suffix == ".pyc":
                    continue
                info = zipfile.ZipInfo(f"{NAME}/{f.relative_to(ROOT).as_posix()}", date_time=(2026, 12, 10, 0, 0, 0))
                info.external_attr = (0o755 if f.suffix in (".sh", ".py") else 0o644) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, f.read_bytes())
                count += 1
    print(f"{target} ({count} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
