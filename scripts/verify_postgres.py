#!/usr/bin/env python3
"""Run PostgreSQL acceptance explicitly; missing DB or skips are failures."""
import os
from pathlib import Path
import sys
import unittest


def main():
    if not os.getenv("TEST_DATABASE_URL"):
        print("PostgreSQL acceptance NOT RUN: set TEST_DATABASE_URL to an isolated disposable PostgreSQL database.", file=sys.stderr)
        return 2
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    suite = unittest.defaultTestLoader.discover(str(root / "tests"), pattern="test_postgres_concurrency.py")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.testsRun or result.skipped:
        print("PostgreSQL acceptance FAILED: zero tests or skipped tests cannot establish acceptance.", file=sys.stderr)
        return 2
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
