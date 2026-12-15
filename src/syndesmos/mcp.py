"""Read-only MCP tools over newline-delimited JSON-RPC on stdio."""

import json
import sys

from .query import COMMANDS, query, schema

PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")


def dispatch(db, method, params):
    if method == "initialize":
        requested = params.get("protocolVersion")
        return dict(
            protocolVersion=requested if requested in PROTOCOLS else PROTOCOLS[0],
            capabilities={"tools": {}},
            serverInfo=dict(name="syndesmos", version="0.1.0"),
        )
    if method == "ping":
        return {}
    if method == "tools/list":
        return {
            "tools": [
                dict(
                    name=cmd,
                    inputSchema=schema(cmd),
                    description=f"Read workspace {cmd} with snapshot and coverage",
                    annotations={"readOnlyHint": True, "openWorldHint": False},
                )
                for cmd in COMMANDS
            ]
        }
    if method == "tools/call":
        args = params.get("arguments", {})
        if not isinstance(args, dict):
            raise ValueError
        result = query(db, params["name"], **args)
        return {
            "content": [{"type": "text", "text": json.dumps(result, sort_keys=True)}],
            "isError": result["status"] != "ok",
        }
    raise LookupError


def serve(db):
    for line in sys.stdin.buffer:
        response = {"jsonrpc": "2.0", "id": None}
        try:
            message = json.loads(line)
            if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
                raise ValueError
            if "id" not in message:
                continue
            response["id"] = message["id"]
            params = message.get("params", {})
            if not isinstance(params, dict):
                raise ValueError
            response["result"] = dispatch(db, message["method"], params)
        except json.JSONDecodeError:
            response["error"] = dict(code=-32700, message="Parse error")
        except (TypeError, ValueError, KeyError):
            response["error"] = dict(code=-32602, message="Invalid parameters")
        except LookupError:
            response["error"] = dict(code=-32601, message="Method not found")
        print(json.dumps(response), flush=True)
