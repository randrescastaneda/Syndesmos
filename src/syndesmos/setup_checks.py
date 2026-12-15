"""Disposable first run and read-only installation checks."""

import platform
import sqlite3
import tempfile
from pathlib import Path

from . import lineage, r_analyzer, stata_analyzer
from .query import query
from .sources import Failure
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


def doctor(database, *, explicit, home=None):
    from .hooks import SETTINGS, configure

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
        else 'Install or repair the Stata extra. Run python -m pip check and from the checkout python -m pip install ".[stata]"',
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
            diagnostics=check["diagnostics"],
        )
        result["workspace_check"] = check["status"]
    else:
        result["workspace_check"] = "No index here. Run syndesmos index . in a project"
    if home is not None:
        results = {}
        for client in SETTINGS:
            try:
                results[client] = configure(
                    database, client, home, install=True, inspect=True
                )
            except Failure as exc:
                results[client] = (
                    "invalid" if exc.status != "unavailable" else exc.detail["reason"]
                )
                if result["status"] == "ok":
                    result["status"] = (
                        "invalid_settings"
                        if exc.status != "unavailable"
                        else "unavailable"
                    )
            except (ValueError, OSError):
                results[client] = "invalid"
                if result["status"] == "ok":
                    result["status"] = "invalid_settings"
        result["hooks"] = results
    return result
