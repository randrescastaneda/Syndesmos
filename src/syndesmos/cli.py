import argparse
import json
import sqlite3
import sys
from functools import partial
from pathlib import Path

from .query import COMMANDS, query, schema
from .sources import Failure
from .store import SCHEMA_VERSION, run


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Failure("usage", "Invalid arguments. See syndesmos --help")


def parse(argv):
    parser = Parser(prog="syndesmos")
    commands = parser.add_subparsers(required=True, dest="command")
    for command in (
        "index",
        "import-run",
        "note",
        "review",
        *COMMANDS,
        "watch",
        "mcp",
        "hook",
        "install",
        "uninstall",
    ):
        sub = commands.add_parser(command, argument_default=argparse.SUPPRESS)
        if command == "index":
            sub.add_argument("root", type=Path)
            sub.add_argument("--project", type=Path, action="append", dest="projects")
        elif command == "import-run":
            sub.add_argument("path", type=Path)
        elif command == "note":
            sub.add_argument("subject")
            sub.add_argument("--claim", required=True)
            sub.add_argument("--author", required=True)
            sub.add_argument("--author-type", choices=["human", "agent"])
            sub.add_argument("--kind", choices=["decision", "assumption", "purpose", "workflow"])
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
                sub.add_argument(flag, type=int if spec["type"] == "integer" else str)
        sub.add_argument("--db", required=True, type=Path)
        if command != "mcp":
            sub.add_argument("--json", action="store_true")
    return vars(parser.parse_args(argv))


def main():
    result = {"schema_version": SCHEMA_VERSION, "digest": None, "diagnostics": []}
    try:
        args = parse(sys.argv[1:])
        db = args.pop("db")
        command = args.pop("command")
        as_json = args.pop("json", False)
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
        if command in ("install", "uninstall"):
            from .hooks import configure

            result.update(configure(db, install=command == "install", **args))
        elif command == "import-run":
            from .observations import load, record

            result.update(run(db, write=partial(record, data=load(args["path"]))))
        elif command in ("note", "review"):
            from .notes import propose, review

            result.update(run(db, write=partial(propose if command == "note" else review, **args)))
        elif command == "index":
            result.update(run(db, **args))
        else:
            result = query(db, command, **args)
    except Failure as error:
        result.update(status=error.status, diagnostics=[error.detail])
    except ValueError:
        result.update(status="usage", diagnostics=[{"reason": "Check query arguments or bounds"}])
    except (OSError, sqlite3.Error, RuntimeError):
        result.update(status="error", diagnostics=[{"reason": "Check paths and database access"}])
    except KeyboardInterrupt:
        return 130

    if "--json" in sys.argv:
        print(json.dumps(result, sort_keys=True))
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
        if result.get("callers") == []:
            print("No resolved callers")
    return 0 if result["status"] == "ok" else 1
