"""Use the existing snapshot as the only registry of project membership."""

import re
import sqlite3
from pathlib import Path

from contextlib import closing
from .store import database_path, open_snapshot
from .sources import Failure


def directory():
    folder = Path.home().resolve() / ".syndesmos/workspaces"
    if folder.resolve() != folder:
        raise Failure("invalid_path", "Refusing redirected workspace directory")
    return folder


def named(name):
    if not re.fullmatch("[a-z][a-z0-9_-]{0,39}", name):
        raise Failure(
            "usage", "Use 1-40 lowercase letters, digits, _ or - starting with a letter"
        )
    path = directory() / f"map-{name}.sqlite"
    if path.is_symlink():
        raise Failure("invalid_path", "Refusing redirected workspace")
    return path


def connect(path):
    path, expected = database_path(path)
    if not path.is_file():
        raise Failure("missing", "Run syndesmos index . or supply an existing --db")
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.5)
    try:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        open_snapshot(db, False, expected)
        return closing(db)
    except Exception:
        db.close()
        raise


def list_maps():
    workspaces, messages, diagnostics = [], [], []
    for path in sorted(directory().glob("map-*.sqlite")):
        name = path.stem[4:]
        try:
            path = named(name)
            if path.is_file() and path.stat().st_size == 0:
                continue  # First registration rolled back before SQLite committed.
            with connect(path) as db:
                roots = sorted(row[0] for row in db.execute("SELECT root FROM members"))
        except (Failure, OSError, sqlite3.Error):
            messages.append(f"Cannot read {path}")
            diagnostics.append(dict(reason=messages[-1]))
            continue
        workspaces.append(dict(name=name, roots=roots))
        messages.append(f"{name}  " + ", ".join(roots))
    return dict(
        status="error" if diagnostics else "ok",
        diagnostics=diagnostics,
        workspaces=workspaces,
        messages=messages or ["Try syndesmos register research ."],
    )
