"""Measure cold indexing and warm CLI hooks against the B01 synthetic example."""

import argparse
import json
import math
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/python/survey.py"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tokens", action="store_true", help="Count with optional tiktoken o200k_base"
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "sample project"
        project.mkdir()
        shutil.copyfile(EXAMPLE, project / "survey.py")
        (project / "secrets.py").write_bytes(b"def SECRET_CANARY(): pass")
        (project / "survey.dta").write_bytes(b"SURVEY_CANARY")
        db = Path(tmp) / "map.sqlite"

        def invoke(*command, payload=None):
            start = time.perf_counter()
            raw = subprocess.check_output(
                [sys.executable, "-I", "-m", "syndesmos", *command, "--db", db],
                cwd=project,
                input=payload,
                timeout=15,
            )
            elapsed = (time.perf_counter() - start) * 1000
            if b"CANARY" in raw:
                raise SystemExit("Excluded metadata in response")
            return json.loads(raw), elapsed

        index, cold = invoke("index", ".", "--json")
        if index["counts"] != dict(files=1, definitions=4, calls=3, unresolved=0):
            raise SystemExit("Unexpected B01 counts")
        payload = json.dumps(
            dict(
                cwd=str(project),
                hook_event_name="UserPromptSubmit",
                prompt="What uses total? PROMPT_CANARY",
            )
        ).encode()
        invoke("hook", payload=payload)
        timings = []
        for _ in range(30):
            result, elapsed = invoke("hook", payload=payload)
            context = result["hookSpecificOutput"]["additionalContext"]
            if len(context) > 3000 or not all(
                word in context for word in ("report", "baseline", index["snapshot"])
            ):
                raise SystemExit("Missing, stale or oversized hook context")
            timings.append(elapsed)
        if b"CANARY" in db.read_bytes():
            raise SystemExit("Excluded metadata in database")
        report = dict(
            python=platform.python_version(),
            platform=platform.system(),
            samples=len(timings),
            cold_ms=round(cold, 2),
            bytes=db.stat().st_size,
            unresolved=index["counts"]["unresolved"],
            context_chars=len(context),
            median_ms=round(statistics.median(timings), 2),
            p95_ms=round(sorted(timings)[math.ceil(len(timings) * 0.95) - 1], 2),
        )
        if args.tokens:
            import tiktoken

            report["o200k_base_tokens"] = len(
                tiktoken.get_encoding("o200k_base").encode(context)
            )
        print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
