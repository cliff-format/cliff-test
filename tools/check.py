"""Run the release gate on Windows, macOS or Linux without invoking a model."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = "benchmark/luna-low-2026-12-25"
STAGES = [
    ("credential scan", "-m", "benchmark", "secret-scan"),
    ("lint", "-m", "ruff", "check", "."),
    ("corpus integrity", "tools/corpus_version.py"),
    ("corpus validation", "-m", "benchmark", "corpus", "validate"),
    ("corpus licensing", "-m", "benchmark", "corpus", "license-check"),
    ("legacy controls", "tests/run_all.py", "--quality"),
    ("conformance and lossless editing", "-m", "benchmark", "accept", "check"),
    ("pipeline controls", "-m", "benchmark", "selfcheck"),
    ("regression suite", "-m", "pytest", "-ra"),
    ("published pilot replay", "-m", "benchmark", "accept", "verify", "--run", BUNDLE),
]


def main() -> int:
    sys.path.insert(0, str(ROOT))
    from benchmark.acceptance.cache import TABLES, token_tables

    try:
        token_tables(*TABLES)
    except (OSError, ValueError) as exc:
        print(f"Cannot start offline checks. {exc}")
        return 1
    env = dict(os.environ, CLIFF_REQUIRE_SIBLINGS="1", PYTHONUTF8="1")
    for name, *args in STAGES:
        print(f"\n== {name} ==", flush=True)
        rc = subprocess.run([sys.executable, *args], env=env, cwd=ROOT).returncode
        if rc:
            print(f"FAIL at {name} (exit {rc})")
            return 1
    print(f"PASS: {len(STAGES)} release checks. Model comparisons are descriptive.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
