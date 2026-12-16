"""Deterministic retrieval simulations, not trials of a coding agent."""

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REVISION = "787b21a642d0bf2c680cbae13f2f407505b24ddb"
CASES = [
    ("household purchasing power", "deflate CPI real income", "deflate"),
    ("combine earnings benefits", "total labor transfers", "total"),
    ("reference scenario", "baseline", "baseline"),
    ("publish results", "report", "report"),
]


def stage(root):
    def git(*args):
        return subprocess.check_output(["git", "--no-replace-objects", *args])

    for file in (
        git("ls-tree", "-r", "--name-only", REVISION, "src", "tests")
        .decode()
        .splitlines()
    ):
        if file.endswith(".py"):
            (root / file).parent.mkdir(parents=True, exist_ok=True)
            (root / file).write_bytes(git("show", REVISION + ":" + file))
    (root / "survey.py").write_bytes(
        git("show", REVISION + ":examples/python/survey.py")
    )


def measure(root, encoding):
    db = root.parent / "map"

    def cli(*args):
        return json.loads(
            subprocess.check_output(
                [sys.executable, "-I", "-m", "syndesmos", *args, "--db", db, "--json"],
                cwd=root,
            )
        )

    start = time.perf_counter()
    cli("index", ".")
    print("index_ms", round(1000 * (time.perf_counter() - start), 1))
    for expanded in (False, True):
        found = 0
        for literal, terms, target in CASES:
            result = cli("search", terms if expanded else literal, "--limit", "3")
            found += target in [r["name"] for r in result["results"]]
        print("expanded" if expanded else "literal", "recall@3", found, len(CASES))

    for question in ("resolve", "inflation"):
        impact = question == "resolve"
        expected = (
            {
                ("src/syndesmos/store.py", 124),
                ("tests/test_workspace.py", 87),
                ("tests/test_workspace.py", 90),
            }
            if impact
            else {("survey.py", 8)}
        )
        for mapped in (False, True):
            start = time.perf_counter()
            evidence = []
            if mapped:
                if impact:
                    result = cli("context", "resolve", "--depth", "2")
                    matches = result["callers"]
                else:
                    result = cli("search", CASES[0][1])
                    first = result["results"][0]
                    detail = cli("context", "@" + first["id"])
                    evidence.append(json.dumps(detail))
                    matches = [detail["definition"]]
                evidence.append(json.dumps(result))
                opened = {m["file"] for m in matches}
                predicted = {(m["file"], m["line"]) for m in matches}
            else:
                pattern = r"\bresolve\(" if impact else r"deflate|cpi|real|income"
                opened = set()
                predicted = set()
                for path in sorted(root.rglob("*.py")):
                    for number, line in enumerate(
                        path.read_text(encoding="utf8").splitlines(), 1
                    ):
                        if re.search(pattern, line, re.I):
                            file = path.relative_to(root).as_posix()
                            opened.add(file)
                            evidence.append(f"{file}:{number} {line}")
                            if (
                                impact
                                and re.search(r"(?<![.\w])resolve\(", line)
                                and "def resolve(" not in line
                            ) or (not impact and "def deflate(" in line):
                                predicted.add((file, number))
            for file in sorted(opened):
                evidence.append((root / file).read_text(encoding="utf8"))
            elapsed = round(1000 * (time.perf_counter() - start), 1)
            print(
                question,
                "map" if mapped else "source",
                dict(
                    correct=len(predicted & expected),
                    missed=len(expected - predicted),
                    extra=len(predicted - expected),
                    irrelevant_files=len(opened - {f for f, _ in expected}),
                    ms=elapsed,
                    tokens=len(
                        encoding.encode("\n".join(evidence), disallowed_special=())
                    )
                    if encoding
                    else None,
                ),
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tokens", action="store_true")
    encoding = None
    if parser.parse_args().tokens:
        import tiktoken

        encoding = tiktoken.get_encoding("o200k_base")
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "project"
        stage(project)
        measure(project, encoding)
