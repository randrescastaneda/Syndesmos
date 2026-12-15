"""One root per database. Replace all facts and metadata in one transaction."""

from contextlib import closing
from pathlib import Path
import sqlite3

from . import python_analyzer
from .sources import Failure, fingerprint, validate

APPLICATION_ID = 0x53594E44  # SYND
SCHEMA_VERSION = 1
TABLES = {
    "snapshot": "root TEXT, digest TEXT, analyzer TEXT",
    "files": "file TEXT PRIMARY KEY, hash TEXT, language TEXT",
    "definitions": "file TEXT, name TEXT, line INTEGER",
    "calls": "file TEXT, caller TEXT, target TEXT, line INTEGER",
    "unresolved": "file TEXT, caller TEXT, line INTEGER, reason TEXT",
}


def refresh(db, root):
    for table in TABLES:
        db.execute(f"DELETE FROM {table}")

    def ingest(file, data, digest):
        facts = python_analyzer.analyze(file, data)
        db.execute("INSERT INTO files VALUES (?, ?, 'python')", (file, digest))
        db.executemany("INSERT INTO definitions VALUES (?, ?, ?)",
                       [(file, *row) for row in facts.definitions])
        db.executemany("INSERT INTO calls VALUES (?, ?, ?, ?)",
                       [(file, *row) for row in facts.calls])
        db.executemany("INSERT INTO unresolved VALUES (?, ?, ?, ?)",
                       [(file, *row) for row in facts.unresolved])

    digest = fingerprint(root, ingest)
    db.execute("INSERT INTO snapshot VALUES (?, ?, ?)",
               (str(root), digest, python_analyzer.VERSION))
    if digest != fingerprint(root):
        raise Failure("stale", "Sources changed during indexing. Retry index")
    return digest


def rows(db, query, *params):
    return [dict(row) for row in db.execute(query, params)]


def lookup(db, name):
    matches = rows(db, "SELECT file, line FROM definitions WHERE name=? ORDER BY file, line", name)
    if not matches:
        return {"status": "unknown"}
    if len(matches) > 1:
        return {"status": "ambiguous", "matches": matches}
    return {"callers": rows(db, """
        SELECT caller, target, file, line, 'static' AS origin FROM calls
        WHERE file=? AND target=? ORDER BY file, line, caller
    """, matches[0]["file"], name)}


def open_snapshot(db, building):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    app_id = db.execute("PRAGMA application_id").fetchone()[0]
    if not version and not app_id and not db.execute("SELECT 1 FROM sqlite_master").fetchone():
        if not building:
            raise Failure("missing", "No completed snapshot. Run index")
        for table, columns in TABLES.items():
            db.execute(f"CREATE TABLE {table} ({columns})")
        db.execute(f"PRAGMA application_id={APPLICATION_ID}")
        db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        return None
    if app_id != APPLICATION_ID or version != SCHEMA_VERSION:
        raise Failure("incompatible", "Unsupported database. Choose a new database")

    snapshots = db.execute("SELECT root, digest, analyzer FROM snapshot LIMIT 2").fetchall()
    if (len(snapshots) != 1 or not all(isinstance(value, str) and value for value in snapshots[0])
            or not Path(snapshots[0]["root"]).is_absolute()
            or "\0" in snapshots[0]["root"]):
        raise Failure("incompatible", "Invalid snapshot metadata. Choose a new database")
    return snapshots[0]


def run(database: Path, root: Path | None = None, name: str | None = None):
    database = database.expanduser().resolve()
    if database.exists() and (not database.is_file() or database.stat().st_nlink > 1):
        raise Failure("invalid_path", "Use a regular database file without hard links")
    building = root is not None
    if building:
        root = root.expanduser().resolve()
        validate(root, database)
        database.parent.mkdir(parents=True, exist_ok=True)
    elif not database.is_file():
        raise Failure("missing", "Run index first")

    # SQLite needs write access to recover a journal left by a killed writer.
    # Query connections cannot create databases or issue SQL writes.
    mode = "rwc" if building else "rw"
    with closing(sqlite3.connect(database.as_uri() + "?mode=" + mode, uri=True)) as db, db:
        db.row_factory = sqlite3.Row
        if not building:
            db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN IMMEDIATE" if building else "BEGIN")
        previous = open_snapshot(db, building)
        if building:
            if previous and Path(previous["root"]) != root:
                raise Failure("root_mismatch", "Use a separate database for each project")
            digest = refresh(db, root)
        else:
            root = Path(previous["root"])
            digest = previous["digest"]
            if not root.is_dir() or root.resolve() != root:
                raise Failure("stale", "Project directory missing or redirected")
            validate(root, database)
            if previous["analyzer"] != python_analyzer.VERSION or fingerprint(root) != digest:
                return {"status": "stale", "digest": digest,
                        "diagnostics": [{"reason": "Sources or analyzer changed. Run index"}]}

        result = {
            "status": "ok", "digest": digest, "analyzer": python_analyzer.VERSION,
            "counts": {table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                       for table in TABLES if table != "snapshot"},
            "diagnostics": rows(db, """
                SELECT file, line, caller, reason FROM unresolved
                ORDER BY file, line, caller, reason
            """),
        }
        if name is not None:
            result.update(lookup(db, name))
        return result
