#!/usr/bin/env python3
"""Scan publishable source files for private residue."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

EXCLUDED_DIRS = {".git", ".mypy_cache", ".pytest_cache", "__pycache__", ".venv", "venv", "build", "dist", ".eggs"}
EXCLUDED_FILES = {"MEMORY.md"}

PATTERNS = [
    ("private product name", re.compile("Fit" + "Commit|" + "fit" + "commit")),
    ("local user name", re.compile("marcus" + "cyrus")),
    ("credential path", re.compile("Documents/" + "Cred" + "entials")),
    ("mac user path", re.compile("/" + "Users" + "/")),
    ("old package name", re.compile("apple-ads-" + "attainment|" + "apple_ads_" + "attainment")),
    ("known account id", re.compile("200" + "10190")),
    ("known Apple Ads id prefix", re.compile(r"\b(?:214|227|228)[0-9]{7}\b")),
    ("GitHub token", re.compile("gh" + "p_" + r"[A-Za-z0-9]+|" + "github_" + "pat_" + r"[A-Za-z0-9_]+")),
    ("OpenAI-style token", re.compile("sk-" + r"[A-Za-z0-9]+")),
    ("private key block", re.compile("BEGIN " + "PRIVATE KEY")),
    ("inline private key env", re.compile("ASA_PRIVATE" + "_KEY=")),
    ("bearer token literal", re.compile("Authorization: " + "Bearer")),
    ("unicode dash", re.compile("[\u2013\u2014]")),
]


def candidate_files() -> list[Path]:
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if path.name in EXCLUDED_FILES:
            continue
        if any(part in EXCLUDED_DIRS for part in path.parts):
            continue
        files.append(path)
    return sorted(files)


def main() -> int:
    hits: list[str] = []
    for path in candidate_files():
        try:
            text = path.read_text()
        except UnicodeDecodeError:
            continue
        rel = path.relative_to(ROOT)
        for line_number, line in enumerate(text.splitlines(), start=1):
            for label, pattern in PATTERNS:
                if pattern.search(line):
                    hits.append(f"{rel}:{line_number}: {label}")

    if hits:
        print("Public safety scan failed:")
        for hit in hits:
            print(hit)
        return 1

    print("Public safety scan passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
