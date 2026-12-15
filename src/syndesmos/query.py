"""The public read-only query contract used by CLI, MCP and hooks."""

import sqlite3

from .sources import Failure
from .store import SCHEMA_VERSION, run

COMMANDS = ("status", "callers", "callees", "impact", "trace", "explain", "runs", "events")
FIELDS = {
    "name": {"type": "string", "minLength": 1},
    "scenario": {"type": "string"},
    "language": {"type": "string"},
    "project_id": {"type": "string"},
    "limit": {"type": "integer", "minimum": 1, "maximum": 100},
    "offset": {"type": "integer", "minimum": 0, "maximum": 1000000},
    "depth": {"type": "integer", "minimum": 1, "maximum": 8},
}


def schema(command):
    keys = ["limit", "offset"]
    if command == "runs":
        keys.append("scenario")
    elif command == "events":
        keys.append("name")
    elif command != "status":
        keys.extend(["name", "project_id"])
        if command not in ("trace", "explain"):
            keys.append("language")
    if command == "impact":
        keys.append("depth")
    return dict(
        type="object",
        additionalProperties=False,
        properties={k: FIELDS[k] for k in keys},
        required=[] if command in ("status", "runs") else ["name"],
    )


def query(db, command, **arguments):
    if command not in COMMANDS:
        raise ValueError
    spec = schema(command)
    for key, value in arguments.items():
        if key not in spec["properties"]:
            raise ValueError
        field = FIELDS[key]
        if field["type"] == "string":
            if not isinstance(value, str) or not value or len(value) > 1024:
                raise ValueError
        elif type(value) is not int or not field["minimum"] <= value <= field["maximum"]:
            raise ValueError
    if any(key not in arguments for key in spec["required"]):
        raise ValueError
    limit = arguments.pop("limit", 50)
    offset = arguments.pop("offset", 0)
    if command == "trace":
        arguments["trace"] = arguments.pop("name")
    result = dict(schema_version=SCHEMA_VERSION, digest=None, diagnostics=[])
    try:
        # Only status pages through diagnostics. Other tools need the first page for
        # context, even on a later page of matches. Fetch one extra row to detect more.
        page = (limit + 1, offset if command == "status" else 0)
        result.update(run(db, direction=command, diagnostic_page=page, **arguments))
    except Failure as exc:
        result.update(status=exc.status, diagnostics=[exc.detail])
    except (OSError, sqlite3.Error, RuntimeError, UnicodeError):
        result.update(status="error", diagnostics=[{"reason": "Cannot read workspace"}])
    if "counts" not in result:
        return result
    for key in (
        "runs",
        "events",
        "notes",
        "matches",
        "callers",
        "callees",
        "impact",
        "lineage",
        "external",
        "diagnostics",
        "projects",
    ):
        if key not in result:
            continue
        values = result[key]
        pageable = key not in ("diagnostics", "projects") or command == "status"
        start = offset if pageable and key != "diagnostics" else 0
        if len(values) > start + limit:
            if pageable:
                result["next_offset"] = offset + limit
            else:
                result["more_context"] = (
                    "Use status with --offset to page through diagnostics and projects"
                )
        result[key] = values[start : start + limit]
    if result.get("next_offset", 0) > FIELDS["offset"]["maximum"]:
        del result["next_offset"]
        result["truncated"] = True
        result["more_context"] = (
            "Reached the offset limit. Narrow the query or index a smaller workspace."
        )
    return result
