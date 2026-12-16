"""The public read-only query contract for CLI lookups."""

import sqlite3

from .sources import Failure
from .store import SCHEMA_VERSION, run

OPTIONS = {
    "graph": ("names", "flow", "language", "project_id", "depth"),
    "search": ("name", "project_id", "language"),
    "context": ("name", "project_id", "language", "depth"),
    "status": (),
    "symbols": ("name", "project_id", "language"),
    "callers": ("name", "project_id", "language"),
    "callees": ("name", "project_id", "language", "resolved_only"),
    "impact": ("name", "project_id", "language", "depth"),
    "trace": ("name", "project_id"),
    "explain": ("name", "project_id"),
    "runs": ("scenario",),
    "events": ("name",),
}
BOUNDS = {"limit": (1, 100), "offset": (0, 1_000_000), "depth": (1, 8)}


def query(db, command, **arguments):
    fields = OPTIONS[command] + ("limit", "offset")
    if (
        "name" in fields
        and "name" not in arguments
        and command not in ("context", "symbols")
    ):
        raise ValueError
    for key, value in arguments.items():
        if key not in fields:
            raise ValueError
        if key == "names":
            if not isinstance(value, list) or not all(
                isinstance(n, str) and 1 <= len(n) <= 1024 for n in value
            ):
                raise ValueError
        elif key == "resolved_only":
            if type(value) is not bool:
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
    resolved_only = arguments.pop("resolved_only", False)
    try:
        # Fetch one extra row for sections paged in SQL.
        result.update(run(db, direction=command, page=(limit + 1, offset), **arguments))
    except Failure as exc:
        result.update(status=exc.status, diagnostics=[exc.detail])
    except (OSError, sqlite3.Error, RuntimeError, UnicodeError):
        result.update(status="error", diagnostics=[{"reason": "Cannot read workspace"}])
    if "counts" not in result:
        if "projects" in result:
            start = offset if command == "status" else 0
            projects = result["projects"]
            projects.sort(key=lambda row: row["id"] != arguments.get("project_id"))
            if len(projects) > start + limit:
                result["more_context"] = (
                    "Refresh, then use status to page through projects."
                )
                if command == "status" and start + limit <= BOUNDS["offset"][1]:
                    result["next_offset"] = start + limit
            result["projects"] = projects[start : start + limit]
        return result
    if result["status"] == "unavailable" and not result["diagnostics"]:
        result["diagnostics"] = [
            {"reason": "Missing analyzer. Check doctor and status for coverage."}
        ]
    if command != "status" and (
        result["counts"]["unresolved"]
        or result["missing"]
        or len(result["projects"]) > limit
    ):
        result["more_context"] = (
            "Use status --json on the same map for projects and warnings. "
            "Page those separately with --offset and the next_offset from status."
        )
    if result.get("relevant_gaps"):
        result["more_context"] = (
            "Use context @ID on this map with the definition ID for relevant gaps. "
            + result.get("more_context", "")
        )
    if resolved_only and "callees" in result:
        all_sites = result["callees"]
        result["callees"] = [site for site in all_sites if not site["reason"]]
        result["filtered"] = len(all_sites) - len(result["callees"])
    if command == "context":
        result["omitted"] = {}
        result["returned"] = {}
        if result.get("truncated"):
            result["more_context"] = (
                "The 1000-name impact cap limits impact and test candidates. "
                "Continue from affected names with callers or impact. "
                + result.get("more_context", "")
            )
        if "overview" in result:
            remaining = result.pop("overview_total", 0) - offset - limit
            if remaining > 0:
                result["omitted"]["overview"] = remaining
            if result["counts"]["unresolved"]:
                result["returned"]["diagnostics"] = 0
                result["omitted"]["diagnostics"] = result["counts"]["unresolved"]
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
        if key == "projects" and command != "status":
            # Page the evidence first so the labels match the visible rows.
            selected = result.get("definition", {}).get(
                "project_id", arguments.get("project_id")
            )
            visible = {
                row["project_id"]
                for section in (
                    "nodes",
                    "symbols",
                    "results",
                    "matches",
                    "overview",
                    "callers",
                    "callees",
                )
                for row in result.get(section, [])
                if "project_id" in row
            }
            values.sort(
                key=lambda row: (row["id"] != selected, row["id"] not in visible)
            )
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
        if command == "context" and (pageable or key == "projects"):
            result["returned"][key] = len(result[key])
            if not already_paged and len(values) > start + limit:
                result["omitted"][key] = len(values) - start - limit
    if result.get("next_offset", 0) > BOUNDS["offset"][1]:
        del result["next_offset"]
        result["truncated"] = True
        result["more_context"] = (
            "Reached the offset limit. Narrow the query or index a smaller workspace."
        )
    if command == "context":
        if "next_offset" in result:
            result["expand"] = (
                "Repeat context for the same selection, map, language and project. "
                f"Use --depth {arguments.get('depth', 3)} --limit {limit} "
                f"--offset {result['next_offset']} for the remaining entries. "
                "Check snapshot before combining pages."
            )
        elif result["status"] == "ambiguous":
            result["expand"] = (
                "Choose a match by project and file, then use context @ID."
            )
        elif "definition" in result:
            result["expand"] = (
                "Check cited lines and uncertain callers. Use callees for unresolved spellings, "
                "explain for notes and events for observations."
            )
        elif "overview" not in result:
            result["expand"] = "Check symbols, scope and analyzer coverage with status."
        if "overview" in result and "diagnostics" in result["omitted"]:
            result["expand"] += " Use status for workspace diagnostics."
    return result
