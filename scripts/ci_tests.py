"""Run the installed package tests with wheel lifecycle checks and a CI summary."""
import os
import sys
import unittest
from pathlib import Path


def main():
    wheel, = Path("dist").glob("*.whl")
    os.environ["SYNDESMOS_TEST_WHEEL"] = str(wheel.resolve())
    suite = unittest.defaultTestLoader.discover("tests")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as report:
            print(f"Python {sys.version.split()[0]} · {result.testsRun} tests · "
                  f"{len(result.skipped)} skipped · {len(result.failures)} failures · "
                  f"{len(result.errors)} errors", file=report)
    if not result.testsRun or not result.wasSuccessful():
        raise SystemExit(1)
    if "--adapters" in sys.argv and result.skipped:
        raise SystemExit("Expected full coverage on Linux with both adapters installed")


if __name__ == "__main__":
    main()
