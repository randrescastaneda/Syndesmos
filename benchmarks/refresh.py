"""Opt-in. Run with an installed checkout. No external tools needed."""

import argparse
import json
import math
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def instrument(args):
    from syndesmos import (
        cli,
        lineage,
        python_analyzer,
        r_analyzer,
        sources,
        stata_analyzer,
        store,
    )

    counts = {
        "reads": 0,
        "bytes": 0,
        "parses": 0,
        "linked_sites": 0,
        "r_files": 0,
        "r_bytes": 0,
        "r_batches": 0,
        "stata_files": 0,
        "stata_bytes": 0,
        "lineage_files": 0,
        "lineage_replays": 0,
    }
    parse_r, statements = r_analyzer.parse, stata_analyzer.statements

    def r_inputs(files):
        counts["r_files"] += len(files)
        counts["r_bytes"] += sum(map(len, files.values()))
        counts["r_batches"] += 1
        return parse_r(files)

    def stata_input(data):
        counts["stata_files"] += 1
        counts["stata_bytes"] += len(data)
        return statements(data)

    ordered_input, stage = lineage.statements, lineage.project

    def scan_ordered(data):
        counts["lineage_files"] += 1
        return ordered_input(data)

    def replay(*args):
        counts["lineage_replays"] += 1
        return stage(*args)

    lineage.statements, lineage.project = scan_ordered, replay
    r_analyzer.parse, stata_analyzer.statements = r_inputs, stata_input
    sources_original, parse, resolve = (
        sources.sources,
        python_analyzer.analyze,
        store.resolve,
    )

    def read(root):
        for path, data in sources_original(root):
            counts["reads"] += 1
            counts["bytes"] += len(data)
            yield path, data

    def analyze(*args, **kwargs):
        counts["parses"] += 1
        return parse(*args, **kwargs)

    def link(graph):
        for item in resolve(graph):
            counts["linked_sites"] += 1
            yield item

    sources.sources, python_analyzer.analyze, store.resolve = read, analyze, link
    sys.argv = ["syndesmos", *args]
    if cli.main():
        raise SystemExit(1)
    print(json.dumps(counts))


def measure(base, n, trials):
    db = base / "map"
    root = base / "project"
    root.mkdir()
    for i in range(n):
        (root / f"f{i}.py").write_bytes(f"def f{i}(): return f{i}() + 1\n".encode())

    def run(*args, repeat=1):
        times = []
        for _ in range(repeat):
            start = time.perf_counter()
            out = subprocess.check_output(
                [sys.executable, __file__, "child", *args, "--db", db, "--json"]
            )
            times.append(round(1000 * (time.perf_counter() - start), 2))
        metrics = json.loads(out.splitlines()[-1])
        metrics.update(
            p50_ms=statistics.median(times),
            p95_ms=sorted(times)[math.ceil(0.95 * repeat) - 1],
            size=db.stat().st_size,
        )
        return metrics

    result = {
        "cold": run("index", root),
        "query": run("callers", "f0", repeat=trials),
        "unchanged": run("refresh"),
    }
    file = root / "f0.py"
    file.write_bytes(file.read_bytes().replace(b"+ 1", b"+ 2"))
    result["edit"] = run("refresh")
    return result


if __name__ == "__main__":
    if sys.argv[1:2] == ["child"]:
        instrument(sys.argv[2:])
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--files", type=int, default=1000)
        parser.add_argument("--trials", type=int, default=20)
        parser.add_argument("--require-reuse", action="store_true")
        args = parser.parse_args()
        with tempfile.TemporaryDirectory() as temp:
            results = measure(Path(temp), args.files, args.trials)
            print(json.dumps(results, indent=2))
            if args.require_reuse and (
                results["unchanged"]["parses"],
                results["edit"]["parses"],
            ) != (0, 1):
                raise SystemExit("Unexpected parse count")
