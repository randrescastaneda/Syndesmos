import argparse
import json
from pathlib import Path
import sqlite3
import sys

from .sources import Failure
from .store import SCHEMA_VERSION, run


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Failure("usage", "Expected index PATH, status or callers NAME with --db FILE")


def parse(argv):
    parser = Parser(prog="syndesmos")
    parser.set_defaults(root=None, name=None)
    commands = parser.add_subparsers(required=True)
    for command in ("index", "status", "callers", "trace", "watch"):
        sub = commands.add_parser(command)
        if command == "index":
            sub.add_argument("root", type=Path)
            sub.add_argument("--project", type=Path, action="append", default=[], dest="projects")
        elif command == "watch":
            sub.add_argument("--interval", type=float, default=2.0)
        elif command == "trace":
            sub.add_argument("trace")
            sub.add_argument("--project-id")
        if command == "callers":
            sub.add_argument("name")
            sub.add_argument("--project-id")
            sub.add_argument("--language")
        sub.add_argument("--db", required=True, type=Path, dest="database")
        sub.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


def main():
    result = {"schema_version": SCHEMA_VERSION, "digest": None, "diagnostics": []}
    try:
        args = parse(sys.argv[1:])
        if hasattr(args, "interval"):
            from .watch import watch
            watch(args.database, args.interval, args.json)
        del args.json
        result.update(run(**vars(args)))
    except Failure as error:
        result.update(status=error.status, diagnostics=[error.detail])
    except (OSError, sqlite3.Error, RuntimeError, UnicodeError):
        result.update(status="error", diagnostics=[{"reason": "Check paths and database access"}])
    except KeyboardInterrupt:
        result.update(status="interrupted", diagnostics=[{"reason": "Operation interrupted"}])

    if "--json" in sys.argv:
        print(json.dumps(result, sort_keys=True))
    else:
        print(result["status"], result["digest"] or "")
        if "counts" in result:
            print(", ".join(f"{count} {key}" for key, count in result["counts"].items()))
        if result.get("callers") == []:
            print("No resolved callers")
        for item in result["diagnostics"]:
            print(item.get("file", ""), item.get("line", ""), item["reason"])
        for edge in result.get("lineage", []):
            print(f"{edge['file']}:{edge['line']} {edge['variable']} <- {edge['input']} (declared)")
        for match in result.get("matches", []):
            print(match["file"], match["line"])
        for site in result.get("callers", []):
            print(f"{site['file']}:{site['line']} {site['caller']} -> {site['target']} (static)")
    return 0 if result["status"] == "ok" else 1
