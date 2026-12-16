"""Opt-in breakdown of refresh work. Only operate on disposable copies."""

import argparse
import json
import math
import os
import platform
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def child(start, args):
    # Patches are confined to this single-command process. The uninstrumented
    # lookups below use the normal installed CLI with no patched functions.
    from syndesmos import cli, python_analyzer, r_analyzer, sources, store
    import refresh

    clock = time.perf_counter_ns
    elapsed = Counter(startup=clock() - start)
    writes = Counter()
    plans = set()

    def timed(label, func):
        def measure(*args, **kwargs):
            before = clock()
            result = func(*args, **kwargs)
            elapsed[label] += clock() - before
            return result

        return measure

    def producer(label, func):
        # Exclude the caller's processing between yielded items.
        def measure(*args, **kwargs):
            before = clock()
            for item in func(*args, **kwargs):
                elapsed[label] += clock() - before
                yield item
                before = clock()
            elapsed[label] += clock() - before

        return measure

    class Connection(sqlite3.Connection):
        def execute(self, sql, parameters=()):
            command = sql.lstrip().split(None, 1)[0].upper()
            if command in ("INSERT", "DELETE", "UPDATE"):
                return self.write(super().execute, sql, parameters)
            if args[0] in ("context", "callers") and command in ("SELECT", "WITH"):
                for row in super().execute("EXPLAIN QUERY PLAN " + sql, parameters):
                    plans.add(row[3])
            return super().execute(sql, parameters)

        def executemany(self, sql, parameters):
            return self.write(super().executemany, sql, parameters)

        def write(self, execute, sql, parameters):
            before = clock()
            result = execute(sql, parameters)
            command = sql.lstrip().split(None, 1)[0].lower()
            elapsed["sql_" + command] += clock() - before
            writes[command] += result.rowcount
            return result

    connect = sqlite3.connect
    sqlite3.connect = lambda *a, **kw: connect(*a, factory=Connection, **kw)
    walk = "fwalk" if sources.DIRECTORY_READS else "walk"

    # Restrict the walk counter to the source reader.
    class Walks:
        def __getattr__(self, attr):
            return getattr(os, attr)

    sources.os = Walks()
    setattr(sources.os, walk, producer("enumerate", getattr(os, walk)))
    sources.sources = producer("source_scan", sources.sources)
    store.adapters.versions = timed("version_checks", store.adapters.versions)
    store.inventory = timed("inventory", store.inventory)
    store.verify_inputs = timed("verify", store.verify_inputs)
    store.resolve = producer("resolve", store.resolve)
    prepared = 0
    convert = store.astuple

    def prepare(symbol):
        nonlocal prepared
        prepared += 1
        return convert(symbol)

    store.astuple = timed("definition_tuple", prepare)
    python_analyzer.analyze = timed("python_parse", python_analyzer.analyze)
    r_analyzer.parse = producer("r_parse", r_analyzer.parse)
    dumps = json.dumps
    output = timed("output_json", dumps)

    def serialize(obj, *a, **kw):
        encode = output if isinstance(obj, dict) and "schema_version" in obj else dumps
        return encode(obj, *a, **kw)

    cli.json.dumps = serialize
    refresh.instrument(args)
    print(
        dumps(
            dict(
                ms={k: round(v / 1e6, 4) for k, v in elapsed.items()},
                writes=writes,
                definitions_prepared=prepared,
                rows_written=sum(writes.values()),
                plans=sorted(plans),
            )
        )
    )


def profile(db, *args):
    start = time.perf_counter_ns()
    data = subprocess.check_output(
        [
            sys.executable,
            "-I",
            __file__,
            "child",
            str(start),
            *args,
            "--db",
            db,
            "--json",
        ]
    )
    elapsed = (time.perf_counter_ns() - start) / 1e6
    reply, counts, detail = map(json.loads, data.splitlines())
    if reply["status"] != "ok":
        raise ValueError("Unexpected profile status")
    return dict(counts, **detail, total_ms=round(elapsed, 3), size=db.stat().st_size)


def warm(db, command, name, trials):
    times = []
    args = [
        sys.executable,
        "-I",
        "-m",
        "syndesmos",
        command,
        name,
        "--db",
        db,
        "--json",
    ]
    for _ in range(trials):
        before = time.perf_counter()
        reply = subprocess.check_output(args)
        times.append(round((time.perf_counter() - before) * 1000, 3))
        if json.loads(reply)["status"] != "ok":
            raise ValueError(f"Unsuccessful {command}")
    return dict(
        samples_ms=times,
        p50_ms=statistics.median(times),
        p95_ms=sorted(times)[math.ceil(0.95 * trials) - 1],
    )


def measure(root, file, name, trials):
    db = root.with_suffix(".sqlite")
    steps = {"cold": profile(db, "index", root), "unchanged": profile(db, "refresh")}
    lookups = {}
    for command in ("callers", "context"):
        steps[command] = profile(db, command, name)
        lookups[command] = warm(db, command, name, trials)
    path = root / file
    stat = path.stat()
    data = path.read_bytes()
    if path.suffix == ".py" and b"+ 1" in data and name == "f0":
        path.write_bytes(data.replace(b"+ 1", b"+ 2", 1))
    else:
        path.write_bytes(data + b"\n# measured edit\n")
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    steps["edit"] = profile(db, "refresh")
    new = path.with_name("refresh_probe" + path.suffix)
    with new.open("xb") as stream:
        stream.write(
            b"def refresh_probe(): pass"
            if path.suffix == ".py"
            else b"refresh_probe <- function() NULL"
        )
    steps["add"] = profile(db, "refresh")
    new.unlink()
    steps["delete"] = profile(db, "refresh")
    for operation in ("unchanged", "callers", "context"):
        if any(
            steps[operation][field]
            for field in (
                "rows_written",
                "linked_sites",
                "parses",
                "r_files",
                "stata_files",
                "lineage_replays",
            )
        ):
            raise ValueError(f"Unexpected analysis or writes during {operation}")
    return dict(steps=steps, warm=lookups)


def run(parent, base):
    import audit

    synthetic = base / "synthetic"
    synthetic.mkdir()
    for i in range(1000):
        (synthetic / f"f{i}.py").write_bytes(
            f"def f{i}(): return f{i}() + 1\n".encode()
        )
    results = {"synthetic": measure(synthetic, "f0.py", "f0", 20)}
    for project in ("pipdata", "do2screen-py"):
        root = base / project
        audit.stage(parent / project, root, audit.PINS[project])
        file, name, _ = audit.EDITS[project]
        results[project] = measure(root, file, name, 20)
        results[project]["revision"] = audit.PINS[project]
    for project, entry in results.items():
        steps = entry["steps"]
        field = "r_files" if project == "pipdata" else "parses"
        if [steps[k][field] for k in ("unchanged", "edit", "add", "delete")] != [
            0,
            1,
            1,
            0,
        ]:
            raise ValueError(f"Unexpected parse count in {project}")
    return dict(
        system=platform.system(),
        machine=platform.machine(),
        python=platform.python_version(),
        sqlite=sqlite3.sqlite_version,
        reference_p95_ms=300,
        projects=results,
    )


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    if sys.argv[1:2] == ["child"]:
        child(int(sys.argv[2]), sys.argv[3:])
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument(
            "parent",
            type=Path,
            help="Parent of clean pinned pipdata and do2screen-py checkouts",
        )
        args = parser.parse_args()
        with tempfile.TemporaryDirectory() as temp:
            print(
                json.dumps(
                    run(args.parent.resolve(), Path(temp).resolve()),
                    indent=2,
                    sort_keys=True,
                )
            )
