"""Manage a single named stdio server without rewriting unrelated TOML."""

import json
import os
import sys
import tomllib
from pathlib import Path

from .hooks import check_interpreter, connect
from .integrations import apply, client_dir, clients, forget, original
from .sources import Failure


def server(database):
    return dict(
        command=sys.executable,
        args=["-I", "-m", "syndesmos", "mcp", "--db", str(database)],
    )


def settings(target):
    if target == "codex":
        return client_dir(target) / "config.toml"
    legacy = client_dir(target) / ".config.json"
    if legacy.exists() or legacy.is_symlink():
        return legacy
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        return client_dir(target) / ".claude.json"
    return Path.home().resolve() / ".claude.json"


def unique(items):
    data = dict(items)
    if len(data) != len(items):
        raise ValueError
    return data


def conflict(key, path):
    raise Failure(
        "conflict", f"Preserving existing {key} in {path}. Review the entry first"
    )


def edit(target, path, before, key, spec, install):
    text = (before or b"").decode()
    if target == "codex":
        config = tomllib.loads(text)
        field = "mcp_servers"
        block = (
            f"\n# Syndesmos {key}\n[{field}.{key}]\n"
            f"command = {json.dumps(spec['command'], ensure_ascii=False)}\n"
            f"args = {json.dumps(spec['args'], ensure_ascii=False)}\n"
        )
    else:
        config = (
            json.loads(text, object_pairs_hook=unique) if before is not None else {}
        )
        field = "mcpServers"
        spec = dict(spec, type="stdio", env={})
    if not isinstance(config, dict) or not isinstance(config.get(field, {}), dict):
        raise ValueError
    servers = config.setdefault(field, {})
    exists = key in servers
    if exists and servers[key] != spec:
        conflict(key, path)
    if exists == install:
        return before
    if install:
        servers[key] = spec
    else:
        del servers[key]
    if target == "codex":
        if install:
            updated = text + block
        else:
            # Codex can drop the leading comment or normalize line endings.
            table = block.split("\n", 2)[2]
            updated = text
            for candidate in (block, table):
                for newline in ("\n", "\r\n"):
                    variant = candidate.replace("\n", newline)
                    if variant in text:
                        updated = text.replace(variant, "", 1)
                        break
                if updated != text:
                    break
        parsed = tomllib.loads(updated)
        parsed.setdefault(field, {})
        if parsed != config:
            conflict(key, path)
    else:
        if not servers:
            del config[field]
        updated = json.dumps(config, indent=2, allow_nan=False) + "\n"
    return updated.encode()


def bind(database, workspace, client, install):
    roots = []
    if install:
        check_interpreter()
        with connect(database) as db:
            roots = [Path(row[0]) for row in db.execute("SELECT root FROM members")]
    key = "syndesmos-" + workspace
    changes, messages = [], []
    for target in clients(client):
        path = settings(target)
        if any(path.is_relative_to(root) for root in roots):
            raise Failure(
                "invalid_path", "Client settings must be outside the workspace"
            )
        before = original(path)
        try:
            after = edit(target, path, before, key, server(database), install)
        except (ValueError, RecursionError) as exc:
            raise Failure(
                "invalid_settings", f"Check the settings format in {path}"
            ) from exc
        changes.append((path, before, after))
        state = "connected" if install else "disconnected"
        messages.append(f"{target} {state} {key} at {path}")
    if not install:
        changes.extend(forget(client, workspace))
    changed = apply(changes)
    if changed:
        messages.append("Restart your client to load the settings.")
    return dict(status="ok", changed=changed, messages=messages)
