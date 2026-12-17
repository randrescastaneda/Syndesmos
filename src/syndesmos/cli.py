import argparse
import json
import sqlite3
import sys
from functools import partial
from importlib.metadata import version as installed_version
from pathlib import Path

from .query import BOUNDS, OPTIONS, query
from .sources import Failure
from .store import SCHEMA_VERSION, run

COMMANDS = {
    "updates": "Show or change shared update preferences, check stable releases or manage notices",
    "projects": "Preview updates to existing maps and agent instructions. Use --apply to write",
    "init": "Set up a project map and portable agent guidance in this folder",
    "register": "Name and index one or more folders, including separate Git worktrees",
    "refresh": "Refresh a map and summarize changed files",
    "workspaces": "List maps and saved Git versions, marking maps containing this directory with *",
    "skill": "Manage a local Syndesmos skill",
    "demo": "Find two callers in a temporary Python example",
    "doctor": "Check runtimes, workspace freshness and optional analyzers",
    "index": "Build or refresh a map of a project directory",
    "graph": "Show file groups or a bounded graph of selected names",
    "search": "Rank exact names and qualified names first, then match words in names, parameters and documentation",
    "context": "Summarize a project or a name, possible calls, affected tests and gaps",
    "symbols": "List definitions or look up an exact name and source location",
    "status": "Check freshness, warning counts by reason and analyzer coverage",
    "callers": "Find possible callers of a symbol",
    "callees": "List calls and file drivers from a symbol",
    "impact": "Follow incoming calls and file drivers",
    "trace": "Trace a Stata variable using a manifest",
    "explain": "Read workflow notes and evidence",
    "note": "Propose a decision with supporting evidence",
    "review": "Approve a draft by ID",
    "import-run": "Import a normalized event summary",
    "runs": "List recorded runs",
    "events": "Read events for a run ID",
    "watch": "Refresh the workspace until interrupted",
}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Failure("usage", f"Invalid arguments. See {self.prog} --help")


def parse(argv):
    parser = Parser(
        prog="syndesmos",
        description="Explore Python, R and Stata projects locally.",
        epilog="Try syndesmos demo, then run syndesmos index . from a project directory.",
    )
    parser.add_argument(
        "--version", action="version", version="%(prog)s " + installed_version("syndesmos")
    )
    commands = parser.add_subparsers(required=True, dest="command", metavar="COMMAND")
    for command, description in COMMANDS.items():
        sub = commands.add_parser(
            command,
            help=description,
            description=description,
            argument_default=argparse.SUPPRESS,
            allow_abbrev=False,
        )
        if command in ("register", "index", "refresh"):
            sub.add_argument(
                "--documentation",
                choices=("hash", "off"),
                help="Keep word hashes only (default hash). Remembered on refresh",
            )
        if command == "updates":
            from .updates import ACTIONS

            sub.add_argument("action", choices=ACTIONS, nargs="?", default="status",
                             help="check now, poll when due, postpone one day, dismiss or set mode")
        elif command == "projects":
            sub.add_argument("--all", dest="every", action="store_true", help="All registered maps")
            sub.add_argument("--client", choices=("codex", "claude", "both"),
                             help="Also add missing guidance for selected clients")
            sub.add_argument("--apply", dest="write", action="store_true", help="Apply changes and refresh stale maps")
        elif command == "init":
            sub.add_argument("root", type=Path, help="Explicit project directory, such as .")
            sub.add_argument(
                "--client", choices=("codex", "claude", "both"), default="codex",
                help="Edit AGENTS.md (default codex), CLAUDE.md or both",
            )
            sub.add_argument("--preview", action="store_true", help="Show the plan without writing")
            sub.add_argument("--remove", action="store_true", help="Remove only unchanged guidance and keep the map")
        elif command == "register":
            sub.add_argument("workspace", metavar="NAME")
            sub.add_argument("root", type=Path)
            sub.add_argument("projects", type=Path, nargs="*", default=[])
        elif command == "skill":
            sub.add_argument("action", choices=("status", "install", "remove"))
            sub.add_argument(
                "--client", choices=("codex", "claude", "both"), required=True
            )
        elif command == "index":
            sub.add_argument(
                "root", type=Path, help="Project directory. Use . for this directory"
            )
            sub.add_argument(
                "--project",
                type=Path,
                action="append",
                dest="projects",
                help="Add a disjoint sibling directory. Repeat for each peer",
            )
        elif command == "import-run":
            sub.add_argument("path", type=Path)
        elif command == "note":
            sub.add_argument("subject")
            sub.add_argument("--claim", required=True)
            sub.add_argument("--author", required=True)
            sub.add_argument("--author-type", choices=["human", "agent"])
            sub.add_argument(
                "--kind", choices=["decision", "assumption", "purpose", "workflow"]
            )
            sub.add_argument("--evidence", action="append")
            sub.add_argument("--depends-on", action="append", type=int)
            sub.add_argument("--replaces", type=int)
            sub.add_argument("--project-id")
        elif command == "review":
            sub.add_argument("note_id", type=int)
            sub.add_argument("--reviewer", required=True)
        elif command == "watch":
            sub.add_argument("--interval", type=float, default=2.0)
        elif command in OPTIONS:
            for field in OPTIONS[command] + ("limit", "offset"):
                if field == "resolved_only":
                    sub.add_argument(
                        "--resolved-only",
                        action="store_true",
                        help="Show linked sites only. Omit this flag to inspect unresolved calls",
                    )
                    continue
                if command == "graph":
                    if field == "names":
                        sub.add_argument(
                            "names", nargs="*", default=[], help="Names or @symbol-IDs"
                        )
                        sub.add_argument(
                            "--format", choices=("mermaid", "json"), default="mermaid"
                        )
                        continue
                    if field == "flow":
                        sub.add_argument(
                            "--direction",
                            dest="flow",
                            choices=("upstream", "downstream", "both"),
                        )
                        continue
                    if field == "offset":
                        continue
                flag = field if field == "name" else "--" + field.replace("_", "-")
                help_text = {
                    "name": "Exact name, @symbol-ID for calls/context, subject or run ID",
                    "language": "python, r or stata",
                    "project_id": "Project ID from workspaces or status --json",
                    "scenario": "Only include runs for this scenario",
                    "offset": "Skip this many matches (default 0)",
                    "limit": "Page size from 1 to 100 (default 50)",
                    "depth": "Maximum distance from 1 to 8 (default 3)",
                }
                sub.add_argument(
                    flag,
                    type=int if field in BOUNDS else str,
                    help=(
                        "Exact name, qualified name or words. JSON why.exact identifies exact matches"
                        if command == "search" and field == "name"
                        else "Optional case-sensitive name or qualified name"
                        if command == "symbols" and field == "name"
                        else "Page size (default 3)"
                        if command in ("context", "search") and field == "limit"
                        else help_text[field]
                    ),
                    **(
                        {"nargs": "?"}
                        if field == "name" and command in ("context", "symbols")
                        else {}
                    ),
                )
        if command not in (
            "demo",
            "updates",
            "skill",
            "register",
            "workspaces",
        ):
            location = sub.add_mutually_exclusive_group()
            if command != "index":
                location.add_argument("--workspace", help="Name assigned with register")
            location.add_argument(
                "--db",
                type=Path,
                help="External SQLite path. Overrides automatic selection under ~/.syndesmos",
            )
        sub.add_argument(
            "--json", action="store_true", help="Print machine-readable JSON"
        )
    return vars(parser.parse_args(argv or ["--help"]))


def display(value):
    # Paths and identifiers can contain terminal control characters.
    text = str(value)
    encoding = sys.stdout.encoding or "utf8"
    if not text.isprintable():
        return json.dumps(text)[1:-1]
    return text.encode(encoding, "backslashreplace").decode(encoding)


def main():
    command = workspace = None
    selector = ""
    graph_json = sys.argv[1:2] == ["graph"] and (
        "--format=json" in sys.argv
        or any(a == "--format" and b == "json" for a, b in zip(sys.argv, sys.argv[1:]))
    )
    result = {"schema_version": SCHEMA_VERSION, "digest": None, "diagnostics": []}
    try:
        args = parse(sys.argv[1:])
        db = args.pop("db", None)
        selector = " --db PATH" if db is not None else ""
        workspace = args.pop("workspace", None)
        if workspace is not None:
            from .workspaces import named

            db = named(workspace)
        explicit = db is not None
        command = args.pop("command")
        args.pop("format", None)
        as_json = args.pop("json", False)
        reuse = False
        if not explicit and command not in ("demo", "skill", "workspaces", "init", "projects", "updates"):
            root = args.get("root", Path.cwd()).expanduser().resolve()
            from .workspaces import select

            if command == "index" and not root.is_dir():
                raise Failure("invalid_path", "Choose an existing project directory")
            db, workspace, reuse = select(root, args.get("projects", ()))
            if command == "index" and reuse:
                args = {k: v for k, v in args.items() if k == "documentation"}
        if command == "watch":
            from .watch import watch

            watch(db, args["interval"], as_json)
        if command == "updates":
            from .updates import manage

            try:
                result.update(manage(args["action"], installed_version("syndesmos")))
            except (ValueError, RecursionError) as exc:
                raise Failure("error", str(exc)) from exc
        elif command == "projects":
            from .project import maintain

            result.update(maintain(db=db, **args))
        elif command == "init":
            from .project import initialize

            result.update(initialize(db=db, **args))
        elif command == "workspaces":
            from .workspaces import list_maps

            result.update(list_maps())
        elif command == "skill":
            from .integrations import skill

            result.update(skill(**args))
        elif command == "demo":
            from .setup_checks import demo

            result = demo()
        elif command == "doctor":
            from .setup_checks import doctor

            result.update(doctor(db, explicit=explicit, **args))
        elif command == "import-run":
            from .observations import load, record

            result.update(run(db, write=partial(record, data=load(args["path"]))))
        elif command in ("note", "review"):
            from .notes import propose, review

            result.update(
                run(db, write=partial(propose if command == "note" else review, **args))
            )
        elif command in ("index", "register", "refresh"):
            result.update(
                run(
                    db,
                    reconcile=command == "refresh" or reuse,
                    direction=command,
                    **args,
                )
            )
        else:
            result = query(db, command, **args)
    except Failure as error:
        result.update(status=error.status, diagnostics=[error.detail])
    except ValueError:
        result.update(
            status="usage", diagnostics=[{"reason": "Check query arguments or bounds"}]
        )
    except (OSError, sqlite3.Error, RuntimeError, OverflowError):
        result.update(
            status="error", diagnostics=[{"reason": "Check paths and database access"}]
        )
    except KeyboardInterrupt:
        return 130

    if workspace and result["status"] != "usage":
        selector = " --workspace " + display(workspace)
    status_hint = "syndesmos status" + selector
    if command == "index" and result["status"] == "ambiguous_workspace":
        result["diagnostics"][0]["reason"] = (
            "Choose syndesmos refresh --workspace NAME or syndesmos refresh --db PATH"
        )
    if result["status"] == "stale":
        for detail in result["diagnostics"]:
            detail["reason"] = detail["reason"].replace(
                "Run index", "Run syndesmos refresh" + selector
            )
    if result["status"] == "missing" and command != "projects":
        reason = (
            f"Check syndesmos workspaces or run syndesmos register {workspace} PATH"
            if workspace
            else "Check the project directory and run syndesmos index ." + selector
        )
        result["diagnostics"] = [dict(reason=reason)]
    if "--json" not in sys.argv and not graph_json:
        from .git_versions import labels

        for label in labels(result.get("projects", [])):
            print(display(label), file=sys.stderr if "mermaid" in result else sys.stdout)
    if "--json" in sys.argv or graph_json:
        print(json.dumps(result, sort_keys=True))
    elif "mermaid" in result:
        print(result["mermaid"])
    elif "messages" in result:
        for message in result["messages"]:
            print(display(message))
    elif command == "doctor" and "runtime" in result:
        print("Workspace", result["workspace_check"])
        for group in ("runtime", "optional"):
            for key, value in result.get(group, {}).items():
                print(group, key, "-", display(value))
        for item in result["diagnostics"][:5]:
            print(display(item["reason"]))
    elif command in ("callers", "demo") and result["status"] == "ok":
        for item in result["callers"]:
            prefix = f"[{item['project_id']}] " if "project_id" in item else ""
            print(
                prefix
                + display(
                    f"{item['file']}:{item['line']}  {item['caller']} -> {item['target']}"
                )
            )
        if not result["callers"]:
            print(
                "No more callers at this offset"
                if args.get("offset")
                else "No resolved callers"
            )
        if "next_offset" in result:
            print("Continue with --offset", result["next_offset"])
        if result.get("truncated"):
            print(result["more_context"])
        if result["counts"]["unresolved"] or result["missing"]:
            print(f"Coverage is incomplete. Check {status_hint} for diagnostics.")
        if result.get("relevant_gaps"):
            print(
                "Possible callers to inspect",
                result["relevant_gaps"]["uncertain_callers"],
            )
            print("Use context @" + result["definition"]["id"] + selector)
        if command == "demo":
            print("Demo complete. Run syndesmos index . inside your own project.")
    elif (
        command in ("index", "register", "refresh", "status")
        and result["status"] == "ok"
    ):
        if workspace:
            print("Workspace", display(workspace))
        print("Database", display(db.expanduser().resolve()))
        counts = result["counts"]
        print(
            ", ".join(
                f"{key.capitalize()} {counts[key]}"
                for key in ("files", "definitions", "calls", "unresolved")
            )
        )
        for reason, count in result.get("unresolved_by_reason", {}).items():
            print("Unresolved", display(reason), count)
        if "changes" in result:
            changes = result["changes"]
            print(
                "Files",
                changes["added"],
                "added,",
                changes["removed"],
                "removed,",
                changes["modified"],
                "modified",
            )
            for change in changes["files"]:
                print(change["change"], display(change["file"]), change["project_id"])
            if changes["truncated"]:
                print("Showing the first 50 changes.")
            if changes["analyzers_changed"]:
                print("Analyzer versions changed.")
        for project in result["projects"]:
            print(
                display(project["label"])
                + (" [" + project["id"] + "]" if command == "status" else ""),
                "missing " + ", ".join(project["missing"])
                if project["missing"]
                else "ready",
            )
        for item in result["diagnostics"][:5]:
            print(display(f"{item['file']}:{item['line'] or '?'}  {item['reason']}"))
        if result.get("truncated"):
            print(result["more_context"])
        elif len(result["diagnostics"]) > 5 or "next_offset" in result:
            print(f"Use {status_hint} --json for details and pagination.")
        if result.get("needs_review"):
            print("Notes needing review", result["needs_review"])
    elif command == "symbols" and result["status"] == "ok":
        for item in result["symbols"]:
            version = f" v{item['version']}" if item.get("version") is not None else ""
            print(
                display(
                    f"[{item['project_id']}] {item['file']}:{item['line']}  {item['language']} {item['kind']} {item['name']}{version} @{item['id']}"
                )
            )
        if not result["symbols"]:
            print("No mapped names on this page.")
        if "next_offset" in result:
            print("Continue with --offset", result["next_offset"])
        if result["counts"]["unresolved"] or result["missing"]:
            print(f"Coverage is incomplete. Check {status_hint} for diagnostics.")
    elif result["status"] == "unknown":
        if command in ("events", "explain"):
            print(
                f"Unknown run ID. Check syndesmos runs{selector}."
                if command == "events"
                else "No notes found for this subject."
            )
            return 1
        print(
            f"unknown - Check the name with syndesmos symbols{selector} and coverage with {status_hint}."
        )
    elif result["status"] == "unavailable":
        if command == "trace":
            print(
                f"unavailable - Check manifest.json for file order and run syndesmos doctor{selector}."
            )
        else:
            print(
                f"unavailable - Run syndesmos doctor{selector} and check the optional analyzers."
            )
    elif result["status"] in ("stale", "missing"):
        print(result["status"])
        for item in result["diagnostics"][:5]:
            print(display(item["reason"]))
        if command == "refresh" and result["status"] == "stale":
            print("Check project paths with syndesmos workspaces.")
    else:
        print(result["status"], result["digest"] or "")
        for key in (
            "definition",
            "results",
            "retrieval",
            "overview",
            "tests",
            "intent",
            "observations",
            "snapshot",
            "expand",
            "returned",
            "omitted",
            "note",
            "notes",
            "run",
            "runs",
            "events",
            "needs_review",
            "counts",
            "projects",
            "missing",
            "matches",
            "relevant_gaps",
            "lineage_gaps",
            "filtered",
            "uncertain_callers",
            "callers",
            "callees",
            "impact",
            "lineage",
            "external",
            "diagnostics",
            "next_offset",
            "more_context",
            "truncated",
        ):
            if key in result and result[key] != []:
                print(key, json.dumps(result[key], indent=2))
    return 0 if result["status"] == "ok" else 1
