"""Disposable first run and read-only installation checks."""

import platform
import sqlite3
import tempfile
from pathlib import Path

from . import lineage, r_analyzer, stata_analyzer
from .query import query
from .store import run


def demo():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "example"
        root.mkdir()
        (root / "survey.py").write_bytes(
            b"def total(labor, transfers):\n    return labor + transfers\n\n"
            b"def report(labor, transfers):\n    return total(labor, transfers)\n\n"
            b"def baseline(labor):\n    return total(labor, 0)\n"
        )
        db = root.parent / "demo.sqlite"
        run(db, root)
        return query(db, "callers", name="total")


def doctor(database, *, explicit):
    try:
        r = r_analyzer.version()
    except OSError:
        r = None
    registry = stata_analyzer.registry_version()
    tracer = lineage.tracer_version()
    optional = {
        "r": r or "Install R with Rscript on PATH",
        "stata": registry
        if registry == "0.6.0"
        else 'Install Stata support from the trusted source with python -I scripts/setup_agent.py install --stata or use python -m pip install ".[stata]" in a standalone environment',
        "lineage": tracer
        if registry == "0.6.0" and tracer == "1.1.0"
        else "Install the Stata extra for registry 0.6.0 and do2screen-py 1.1.0",
    }
    result = dict(
        runtime={"python": platform.python_version(), "sqlite": sqlite3.sqlite_version},
        optional=optional,
        status="ok",
    )
    if explicit or database.exists():
        check = query(database, "status")
        result.update(
            status=check["status"],
            digest=check["digest"],
            projects=check.get("projects", []),
            diagnostics=check["diagnostics"],
        )
        result["workspace_check"] = check["status"]
    else:
        result["workspace_check"] = "No index here. Run syndesmos index . in a project"
    return result
