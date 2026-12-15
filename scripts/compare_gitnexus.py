"""Compare static call pairs on fixed synthetic inputs. Never modify a user's index."""

import argparse
import json
import os
import sqlite3
import subprocess
import tempfile
from pathlib import Path
from time import perf_counter

from syndesmos.store import run

VERSION = "1.6.13-rc.260"
EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
PYTHON = "python/survey.py"
STATA = "stata/price_report.ado"
REFERENCE = {
    (PYTHON, "report", PYTHON, "total"),
    (PYTHON, "baseline", PYTHON, "total"),
    (PYTHON, "report", PYTHON, "deflate"),
    ("python/combined.py", "combined", PYTHON, "total"),
    ("r/survey/R/report.R", "report", "r/prices/R/deflate.R", "deflate"),
    (STATA, "price_report", STATA, "price_check"),
}
QUERY = """MATCH (a:Function)-[r:CodeRelation {type:'CALLS'}]->(b:Function)
RETURN a.filePath, a.name, b.filePath, b.name"""


def stage(root):
    # Never forward a checkout, user-supplied directory or extra project files.
    paths = {path for pair in REFERENCE for path in (pair[0], pair[2])}
    for package in ("prices", "survey"):
        paths.update(f"r/{package}/{name}" for name in ("DESCRIPTION", "NAMESPACE"))
    for path in sorted(paths):
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if path == "python/combined.py":
            target.write_bytes(
                b"from survey import total\n\ndef combined():\n    return total(1, 2)\n"
            )
        else:
            source = EXAMPLES / path
            if source.resolve() != source:
                raise ValueError("Refusing linked example")
            target.write_bytes(source.read_bytes())


def native(root, db):
    projects = [root / p for p in ("r/prices", "r/survey", "stata")]
    status = run(db, root / "python", projects=projects)
    if any(p["missing"] for p in status["projects"]):
        raise SystemExit(
            "Install Rscript and the Stata extra for the three-language comparison"
        )
    with sqlite3.connect(db) as connection:
        rows = connection.execute("""
            SELECT m.root, a.file, a.name, n.root, b.file, b.name
            FROM sites s JOIN definitions a ON a.id=s.owner JOIN definitions b ON b.id=s.target
            JOIN members m ON m.id=a.member JOIN members n ON n.id=b.member
            WHERE s.kind='CALLS'
        """)
        return {
            (
                (Path(m) / a).relative_to(root).as_posix(),
                caller,
                (Path(n) / b).relative_to(root).as_posix(),
                target,
            )
            for m, a, caller, n, b, target in rows
        }


def parse(output):
    # Pinned CLI returns a JSON envelope containing a markdown table.
    payload = json.loads(output.strip().splitlines()[-1])
    lines = payload["markdown"].splitlines()
    if (
        lines[:2]
        != [
            "| a.filePath | a.name | b.filePath | b.name |",
            "| --- | --- | --- | --- |",
        ]
        or len(lines) - 2 != payload["row_count"]
        or payload["row_count"] >= 100
    ):
        raise ValueError("Unexpected or truncated GitNexus table")
    pairs = set()
    for row in lines[2:]:
        fields = tuple(s.strip() for s in row.strip("|").split("|"))
        if len(fields) != 4 or not all(fields):
            raise ValueError("Unexpected GitNexus call pair")
        pairs.add(fields)
    return pairs, payload["graph_integrity"]["status"]


def provider(executable, root):
    home = root.parent / "home"
    home.mkdir()
    env = {
        k: os.environ[k]
        for k in ("PATH", "SystemRoot", "TEMP", "TMP")
        if k in os.environ
    }
    env.update(
        HOME=str(home), USERPROFILE=str(home), XDG_CONFIG_HOME=str(home / "config")
    )

    def invoke(*args):
        return subprocess.check_output(
            [executable, *args], cwd=root.parent, timeout=120, env=env, encoding="utf8"
        )

    if invoke("--version").strip() != VERSION:
        raise SystemExit(f"Expected gitnexus {VERSION}")
    invoke("analyze", "--skip-git", "--index-only", "--skip-fts", root.name)
    return parse(invoke("cypher", "-r", root.name, "--limit", "100", QUERY))


def score(baseline, candidates):
    return {
        name: dict(
            matched=len(pairs & REFERENCE),
            missing=sorted(REFERENCE - pairs),
            extra=sorted(pairs - REFERENCE),
        )
        for name, pairs in (
            ("native", baseline),
            ("provider", candidates),
            ("combined", baseline | candidates),
        )
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "executable", type=Path, help="Path to pinned GitNexus executable"
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve() / "sample"
        stage(root)
        start = perf_counter()
        baseline = native(root, root.parent / "native.sqlite")
        middle = perf_counter()
        candidates, integrity = provider(args.executable.absolute(), root)
        report = score(baseline, candidates)
        report.update(
            version=VERSION,
            reference_pairs=len(REFERENCE),
            integrity=integrity,
            native_seconds=round(middle - start, 3),
            provider_seconds=round(perf_counter() - middle, 3),
        )
        print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
