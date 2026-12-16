"""The public read-only query contract for CLI lookups."""

import sqlite3

from .sources import Failure
from .store import SCHEMA_VERSION, run

OPTIONS = {
    "graph": ("names", "flow", "language", "project_id", "depth"),
    "search": ("name", "project_id", "language"),
    "context": ("name", "project_id", "language", "depth"),
    "status": (),
    "symbols": ("project_id", "language"),
    "callers": ("name", "project_id", "language"),
    "callees": ("name", "project_id", "language"),
    "impact": ("name", "project_id", "language", "depth"),
    "trace": ("name", "project_id"),
    "explain": ("name", "project_id"),
    "runs": ("scenario",),
    "events": ("name",),
}
BOUNDS = {"limit": (1, 100), "offset": (0, 1_000_000), "depth": (1, 8)}


def query(db, command, **arguments):
    fields = OPTIONS[command] + ("limit", "offset")
    if "name" in fields and "name" not in arguments and command != "context":
        raise ValueError
    for key, value in arguments.items():
        if key not in fields:
            raise ValueError
        if key == "names":
            if not isinstance(value, list) or not all(
                isinstance(n, str) and 1 <= len(n) <= 1024 for n in value
            ):
                raise ValueError
        elif key in BOUNDS:
            low, high = BOUNDS[key]
            if type(value) is not int or not low <= value <= high:
                raise Failure("usage", f"Use --{key} between {low} and {high}")
        elif not isinstance(value, str) or not 1 <= len(value) <= 1024:
            raise ValueError
    limit = arguments.pop("limit", 3 if command in ("context", "search") else 50)
    offset = arguments.pop("offset", 0)
    if command == "graph" and offset:
        raise ValueError
    if command == "trace":
        arguments["trace"] = arguments.pop("name")
    result = dict(schema_version=SCHEMA_VERSION, digest=None, diagnostics=[])
    try:
        # Only status pages through diagnostics. Other tools need the first page for
        # context, even on a later page of matches. Fetch one extra row to detect more.
        result.update(run(db, direction=command, page=(limit + 1, offset), **arguments))
    except Failure as exc:
        result.update(status=exc.status, diagnostics=[exc.detail])
    except (OSError, sqlite3.Error, RuntimeError, UnicodeError):
        result.update(status="error", diagnostics=[{"reason": "Cannot read workspace"}])
    if "counts" not in result:
        return result
    if command == "context":
        result.setdefault("expand", "Use --offset for more or status for coverage")
        result["omitted"] = {}
        for k in (
            "uncertain_callers",
            "callers",
            "callees",
            "impact",
            "tests",
            "diagnostics",
            "intent",
            "observations",
        ):
            if k in result and len(result[k]) > limit + offset:
                result["omitted"][k] = len(result[k]) - limit - offset
        if "definition" not in result and result["counts"]["unresolved"] > limit:
            result["omitted"]["diagnostics"] = result["counts"]["unresolved"] - limit
    for key in (
        "results",
        "tests",
        "overview",
        "intent",
        "observations",
        "runs",
        "events",
        "notes",
        "matches",
        "symbols",
        "uncertain_callers",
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
        focused = (
            key == "diagnostics" and command == "context" and "definition" in result
        )
        pageable = (
            focused or key not in ("diagnostics", "projects") or command == "status"
        )
        already_paged = key in ("symbols", "overview") or (
            key == "diagnostics" and not focused
        )
        start = offset if pageable and not already_paged else 0
        if len(values) > start + limit:
            if command == "graph" and key == "matches":
                result["truncated"] = True
                result["more_context"] = (
                    "Use symbols --json to select an exact @ID, or increase --limit."
                )
            elif pageable:
                result["next_offset"] = offset + limit
            elif "more_context" not in result:
                result["more_context"] = (
                    "Use status with --offset to page through diagnostics and projects"
                )
        result[key] = values[start : start + limit]
    if result.get("next_offset", 0) > BOUNDS["offset"][1]:
        del result["next_offset"]
        result["truncated"] = True
        result["more_context"] = (
            "Reached the offset limit. Narrow the query or index a smaller workspace."
        )
    return result
