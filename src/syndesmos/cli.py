import argparse
import json
import sqlite3
import sys
from functools import partial
from importlib.metadata import version
from pathlib import Path

from .query import COMMANDS, query, schema
from .sources import Failure
from .store import SCHEMA_VERSION, member_id, run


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
        "--version", action="version", version="%(prog)s " + version("syndesmos")
    )
    commands = parser.add_subparsers(required=True, dest="command", metavar="COMMAND")
    descriptions = {
        "connect": "Connect a named workspace to a client over read-only MCP",
        "disconnect": "Remove a matching client MCP entry",
        "plugin": "Build a private Codex and Claude Code marketplace",
        "register": "Name and index one or more project directories",
        "refresh": "Refresh every registered project by workspace name",
        "workspaces": "List registered workspaces and project paths",
        "skill": "Manage a local Syndesmos skill",
        "demo": "Find two callers in a temporary Python example",
        "doctor": "Check runtimes, workspace freshness and optional hook settings",
        "index": "Build or refresh a map of a project directory",
        "status": "Check freshness, counts and analyzer coverage",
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
        "mcp": "Serve read-only queries over stdio",
        "install": "Add client hooks to an explicit home",
        "uninstall": "Remove matching client hooks",
        "hook": "Handle a client event on stdin",
    }
    for command, description in descriptions.items():
        sub = commands.add_parser(
            command,
            help=description,
            description=description,
            argument_default=argparse.SUPPRESS,
        )
        if command in ("connect", "disconnect"):
            sub.add_argument("--workspace", required=True)
            sub.add_argument(
                "--client", choices=("codex", "claude", "both"), required=True
            )
        elif command == "plugin":
            sub.add_argument("workspace", metavar="NAME")
        elif command == "register":
            sub.add_argument("workspace", metavar="NAME")
            sub.add_argument("root", type=Path)
            sub.add_argument("projects", type=Path, nargs="*", default=[])
        elif command == "refresh":
            sub.add_argument("--workspace", required=True)
        elif command == "skill":
            sub.add_argument("action", choices=("status", "install", "remove"))
            sub.add_argument(
                "--client", choices=("codex", "claude", "both"), required=True
            )
        elif command == "doctor":
            sub.add_argument(
                "--home",
                type=Path,
                help="Inspect Codex and Claude hook settings under this home",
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
        elif command in ("install", "uninstall"):
            sub.add_argument("--home", type=Path, required=True)
            sub.add_argument("--client", choices=["codex", "claude"], required=True)
        elif command == "watch":
            sub.add_argument("--interval", type=float, default=2.0)
        elif command in COMMANDS:
            for field, spec in schema(command)["properties"].items():
                flag = field if field == "name" else "--" + field.replace("_", "-")
                help_text = {
                    "name": "Exact symbol, subject or run ID",
                    "language": "python, r or stata",
                    "project_id": "Project ID from status --json",
                    "scenario": "Only include runs for this scenario",
                    "offset": "Skip this many matches (default 0)",
                    "limit": "Page size from 1 to 100 (default 50)",
                    "depth": "Maximum distance from 1 to 8 (default 3)",
                }
                sub.add_argument(
                    flag,
                    type=int if spec["type"] == "integer" else str,
                    help=help_text[field],
                )
        if command not in (
            "demo",
            "skill",
            "register",
            "plugin",
            "workspaces",
            "refresh",
            "connect",
            "disconnect",
        ):
            location = sub.add_mutually_exclusive_group()
            if command != "index":
                location.add_argument("--workspace", help="Name assigned with register")
            location.add_argument(
                "--db",
                type=Path,
                help="External SQLite path. Defaults to a per-directory map under ~/.syndesmos",
            )
        if command != "mcp":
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
    result = {"schema_version": SCHEMA_VERSION, "digest": None, "diagnostics": []}
    try:
        args = parse(sys.argv[1:])
        db = args.pop("db", None)
        workspace = args.pop("workspace", None)
        if workspace is not None:
            from .workspaces import named

            db = named(workspace)
        explicit = db is not None
        command = args.pop("command")
        as_json = args.pop("json", False)
        if not explicit and command not in ("demo", "skill", "workspaces"):
            root = args.get("root", Path.cwd()).expanduser().resolve()
            db = Path.home() / ".syndesmos" / (member_id(root) + ".sqlite")
        if command == "mcp":
            from .mcp import serve

            serve(db)
            return 0
        if command == "watch":
            from .watch import watch

            watch(db, args["interval"], as_json)
        if command == "hook":
            from .hooks import hook

            hook(db)
            return 0
        if command in ("connect", "disconnect"):
            from .bindings import bind

            result.update(bind(db, workspace, install=command == "connect", **args))
        elif command == "plugin":
            from .plugins import package

            result.update(package(db, workspace))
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
        elif command in ("install", "uninstall"):
            from .hooks import configure

            result.update(configure(db, install=command == "install", **args))
        elif command == "import-run":
            from .observations import load, record

            result.update(run(db, write=partial(record, data=load(args["path"]))))
        elif command in ("note", "review"):
            from .notes import propose, review

            result.update(
                run(db, write=partial(propose if command == "note" else review, **args))
            )
        elif command in ("index", "register", "refresh"):
            result.update(run(db, reconcile=command == "refresh", **args))
        else:
            result = query(db, command, **args)
    except Failure as error:
        result.update(status=error.status, diagnostics=[error.detail])
    except ValueError:
        result.update(
            status="usage", diagnostics=[{"reason": "Check query arguments or bounds"}]
        )
    except (OSError, sqlite3.Error, RuntimeError):
        result.update(
            status="error", diagnostics=[{"reason": "Check paths and database access"}]
        )
    except KeyboardInterrupt:
        return 130

    if workspace and result["status"] == "stale":
        for detail in result["diagnostics"]:
            detail["reason"] = detail["reason"].replace(
                "Run index", f"Run syndesmos refresh --workspace {workspace}"
            )
    if workspace and result["status"] == "missing":
        result["diagnostics"] = [
            dict(
                reason=f"Check syndesmos workspaces or run syndesmos register {workspace} PATH"
            )
        ]
    status_hint = "syndesmos status" + (
        " --workspace " + display(workspace) if workspace else ""
    )
    if "--json" in sys.argv:
        print(json.dumps(result, sort_keys=True))
    elif "messages" in result:
        for message in result["messages"]:
            print(display(message))
    elif command == "doctor" and "runtime" in result:
        print("Workspace", result["workspace_check"])
        if "hooks" in result:
            print("Checking hooks for this interpreter and database only.")
        for group in ("runtime", "optional", "hooks"):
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
        if result["counts"]["unresolved"] or any(
            p["missing"] for p in result["projects"]
        ):
            print(f"Coverage is incomplete. Check {status_hint} for diagnostics.")
        if command == "demo":
            print("Demo complete. Run syndesmos index . inside your own project.")
    elif (
        command in ("index", "register", "refresh", "status")
        and result["status"] == "ok"
    ):
        if command == "register":
            print("Try syndesmos status --workspace", display(workspace))
        print("Database", display(db.expanduser().resolve()))
        counts = result["counts"]
        print(
            ", ".join(
                f"{key.capitalize()} {counts[key]}"
                for key in ("files", "definitions", "calls", "unresolved")
            )
        )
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
            print("Use status --json for details and pagination.")
        if result.get("needs_review"):
            print("Notes needing review", result["needs_review"])
    elif command in ("install", "uninstall") and result["status"] == "ok":
        print(
            result["client"],
            "hooks",
            "updated" if result["changed"] else "unchanged",
            "for this interpreter and database",
        )
        if result.get("other_hooks"):
            print(
                "Other Syndesmos hooks remain. Avoid overlapping workspaces to prevent duplicate context."
            )
    elif result["status"] == "unknown":
        print(
            f"unknown - Check the exact name, project and language with {status_hint}."
        )
    elif result["status"] == "unavailable":
        if command in ("install", "connect", "plugin") and result["diagnostics"]:
            print("unavailable -", display(result["diagnostics"][0]["reason"]))
        else:
            print(
                "unavailable - Run syndesmos doctor and check the optional analyzers."
            )
    elif result["status"] in ("stale", "missing") and workspace:
        print(result["status"])
        for item in result["diagnostics"][:5]:
            print(display(item["reason"]))
        if result["status"] == "stale":
            if command == "refresh":
                print("Check registered project paths with syndesmos workspaces.")
            elif not any(
                "refresh --workspace" in d["reason"] for d in result["diagnostics"]
            ):
                print("Run syndesmos refresh --workspace", display(workspace))
    elif result["status"] in ("stale", "missing"):
        print(
            result["status"],
            "- Run syndesmos index . from the project root, or repeat your original index command. Check --db if you selected a database.",
        )
    else:
        print(result["status"], result["digest"] or "")
        for key in (
            "note",
            "notes",
            "run",
            "runs",
            "events",
            "needs_review",
            "counts",
            "projects",
            "matches",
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
