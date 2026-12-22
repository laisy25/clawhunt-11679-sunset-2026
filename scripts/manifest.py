#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Write evidence/MANIFEST.sha256 for the delivered package.

    python scripts/manifest.py            # write
    python scripts/manifest.py --check    # verify
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "evidence" / "MANIFEST.sha256"
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules"}
SKIP_FILES = {MANIFEST.relative_to(ROOT).as_posix()}


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def walk() -> list[Path]:
    files = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if rel.as_posix() in SKIP_FILES:
            continue
        files.append(p)
    return files


def render() -> str:
    lines = []
    for p in walk():
        lines.append(f"{digest(p)}  {p.relative_to(ROOT).as_posix()}")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    text = render()
    if "--check" in argv:
        if not MANIFEST.exists() or MANIFEST.read_text("utf8") != text:
            print("MANIFEST OUT OF DATE; run python scripts/manifest.py")
            return 1
        print(f"OK: {len(text.splitlines())} files match evidence/MANIFEST.sha256")
        return 0
    MANIFEST.parent.mkdir(exist_ok=True)
    MANIFEST.write_text(text, encoding="utf8", newline="\n")
    print(f"wrote evidence/MANIFEST.sha256 ({len(text.splitlines())} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
