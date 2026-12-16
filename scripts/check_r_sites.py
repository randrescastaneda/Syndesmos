"""Compare explicit pipdata to pipload sites against the pinned pilot inventory."""

import argparse
import csv
import shutil
import sqlite3
import subprocess
import tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path

from syndesmos.store import run

REVISIONS = {
    "pipdata": "776ea813bd14abd081678925c5efe0aa9ea9e858",
    "pipload": "336adbe7549b09b8470f4d017f614cb6409135ef",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("parent", type=Path)
    args = parser.parse_args()
    reference = Path(__file__).resolve().parents[1] / "benchmarks/pip-sites.csv"
    with reference.open(encoding="utf8") as stream:
        expected = Counter(
            (r["caller"], r["target"], r["file"], int(r["line"])) for r in csv.DictReader(stream)
        )
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for project, revision in REVISIONS.items():
            source = args.parent / project

            def git(*command):
                return subprocess.check_output(["git", "-C", source, *command]).strip()

            if git("rev-parse", "HEAD").decode() != revision or git("status", "--porcelain"):
                raise SystemExit(f"Need a clean {project} at {revision}")
            dest = root / project
            shutil.copytree(source / "R", dest / "R", symlinks=True)
            for file in ["DESCRIPTION", "NAMESPACE"]:
                shutil.copyfile(source / file, dest / file, follow_symlinks=False)
        database = root / "map"
        run(database, root / "pipdata", projects=[root / "pipload"])
        with closing(sqlite3.connect(database)) as db:
            actual = Counter(
                db.execute("""
                SELECT 'pipdata::'||a.name, 'pipload::'||b.name, a.file, s.line FROM sites s
                JOIN definitions a ON a.id=s.owner JOIN definitions b ON b.id=s.target
                WHERE s.package='pipload' AND a.member!=b.member AND s.kind='CALLS'
            """)
            )
        matched = actual & expected
        print(
            f"{matched.total()}/{expected.total()} sites, "
            f"{len({r[:2] for r in matched})} pairs, {len({r[1] for r in matched})} targets"
        )
        if actual != expected:
            raise SystemExit(f"Missing {expected - actual}, extra {actual - expected}")


if __name__ == "__main__":
    main()
