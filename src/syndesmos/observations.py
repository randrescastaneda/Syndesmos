"""Import normalized event summaries. No raw log, argument or value fields."""

import json
import re
from datetime import datetime, timezone

from .sources import Failure

MAX_BYTES = 1_048_576
MAX_EVENTS = 5000
HEADER = {"version", "run_id", "scenario", "snapshot", "coverage", "events"}
EVENT = {"sequence", "parent", "language", "file", "symbol"}
LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")


def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def load(path):
    error = Failure("invalid_run", "Expected a bounded version 1 event summary")
    if not path.is_file() or path.is_symlink():
        raise error
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise error
    try:
        record = json.loads(data.decode("utf8"), object_pairs_hook=unique_fields)
    except (ValueError, RecursionError) as exc:
        raise error from exc
    if (
        not isinstance(record, dict)
        or set(record) != HEADER
        or type(record["version"]) is not int
        or record["version"] != 1
        or not all(
            isinstance(record[k], str) and LABEL.fullmatch(record[k])
            for k in ("run_id", "scenario")
        )
        or record["coverage"] not in ("partial", "complete", "unknown")
        or not isinstance(record["events"], list)
        or not 1 <= len(record["events"]) <= MAX_EVENTS
    ):
        raise error
    return record


def resolve_event(db, event, position):
    error = Failure(
        "invalid_run", "Expected a unique indexed symbol and valid event order", sequence=position
    )
    if (
        not isinstance(event, dict)
        or not EVENT <= event.keys() <= EVENT | {"project_id", "line"}
        or type(event["sequence"]) is not int
        or event["sequence"] != position
    ):
        raise error
    parent = event["parent"]
    if parent is not None and (type(parent) is not int or not 1 <= parent < position):
        raise error
    for key in ("symbol", "language", "file", "project_id"):
        if key in event and (
            not isinstance(event[key], str)
            or not event[key].isprintable()
            or not 1 <= len(event[key]) <= 1024
        ):
            raise error
    if "line" in event and (type(event["line"]) is not int or not 1 <= event["line"] <= 2**31):
        raise error
    rows = db.execute(
        """
        SELECT id, member, language, file, line, name FROM definitions
        WHERE name=:symbol AND file=:file AND language=:language
        AND kind IN ('function','program','file','class','method')
        AND (:project_id IS NULL OR member=:project_id)
        AND (:line IS NULL OR line=:line) LIMIT 2
    """,
        {"project_id": None, "line": None, **event},
    ).fetchall()
    if len(rows) != 1:
        raise error
    # Store only the index's canonical identity and location, including across refresh.
    return (position, parent, *rows[0])


def record(db, snapshot, *, data):
    if data["snapshot"] != snapshot["id"]:
        raise Failure("snapshot_mismatch", "Run must describe the current workspace snapshot")
    db.execute("""CREATE TABLE IF NOT EXISTS runs (
        run_id TEXT PRIMARY KEY, scenario TEXT, snapshot TEXT, coverage TEXT,
        event_count INTEGER, imported_at TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS events (
        run_id TEXT, sequence INTEGER, parent INTEGER, symbol_id TEXT,
        project_id TEXT, language TEXT, file TEXT, line INTEGER, symbol TEXT,
        PRIMARY KEY(run_id, sequence))""")
    run_id = data["run_id"]
    if db.execute("SELECT 1 FROM runs WHERE run_id=?", (run_id,)).fetchone():
        raise Failure("duplicate_run", "Run IDs are immutable. Use a new ID")
    events = [resolve_event(db, event, i) for i, event in enumerate(data["events"], 1)]
    db.execute(
        "INSERT INTO runs VALUES (?,?,?,?,?,?)",
        (
            run_id,
            data["scenario"],
            snapshot["id"],
            data["coverage"],
            len(events),
            datetime.now(timezone.utc).isoformat(),
        ),
    )
    db.executemany(
        "INSERT INTO events VALUES (?,?,?,?,?,?,?,?,?)", [(run_id, *event) for event in events]
    )
    return {"run": read(db, snapshot, run_id)["run"]}


def read(db, snapshot, run_id=None, scenario=None):
    present = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='runs'"
    ).fetchone()
    records = []
    if present:
        for row in db.execute(
            """SELECT * FROM runs WHERE (? IS NULL OR run_id=?)
                             AND (? IS NULL OR scenario=?) ORDER BY run_id""",
            (run_id, run_id, scenario, scenario),
        ):
            records.append(dict(row, origin="observed", outdated=row["snapshot"] != snapshot["id"]))
    if run_id is None:
        return {"runs": records}
    if not records:
        return {"status": "unknown"}
    events = db.execute("SELECT * FROM events WHERE run_id=? ORDER BY sequence", (run_id,))
    return {"run": records[0], "events": [dict(e, origin="observed") for e in events]}
