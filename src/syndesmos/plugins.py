"""Generate a private local marketplace bound to one interpreter and map."""

import json
from importlib.metadata import version
from pathlib import Path

from .bindings import server
from .hooks import check_interpreter, connect
from .integrations import SKILL, apply, original
from .sources import Failure


def encoded(value):
    return (json.dumps(value, indent=2) + "\n").encode()


def package(database, workspace):
    check_interpreter()
    name = f"syndesmos-{workspace}"
    market = f"{name}-local"
    root = Path.home().resolve() / ".syndesmos/plugins" / name
    with connect(database) as db:
        for (member,) in db.execute("SELECT root FROM members"):
            path = Path(member)
            if root.is_relative_to(path) or path.is_relative_to(root):
                raise Failure(
                    "invalid_path", "Plugin files must be outside the workspace"
                )
    source = "./plugins/" + name
    plugin = root / source
    description = f"Explore the {workspace} Syndesmos workspace with read-only tools"
    metadata = dict(name=name, description=description, version=version("syndesmos"))
    codex = dict(
        name=market,
        interface=dict(displayName=f"Syndesmos {workspace}"),
        plugins=[
            dict(
                name=name,
                source=dict(source="local", path=source),
                policy=dict(installation="AVAILABLE", authentication="ON_INSTALL"),
                category="Productivity",
            )
        ],
    )
    claude = dict(
        name=market,
        owner=dict(name="Syndesmos"),
        description=description,
        plugins=[dict(name=name, source=source, description=description)],
    )
    files = {
        root / ".agents/plugins/marketplace.json": encoded(codex),
        root / ".claude-plugin/marketplace.json": encoded(claude),
        plugin / ".codex-plugin/plugin.json": encoded(
            dict(metadata, skills="./skills/", mcpServers="./.mcp.json")
        ),
        plugin / ".claude-plugin/plugin.json": encoded(
            dict(metadata, author=dict(name="Syndesmos"))
        ),
        plugin / ".mcp.json": encoded(dict(mcpServers={name: server(database)})),
        plugin / "skills/syndesmos/SKILL.md": SKILL.read_bytes(),
    }
    changes = []
    for path, content in files.items():
        before = original(path)
        if before is not None and before != content:
            raise Failure("conflict", f"Review the existing plugin file {path}")
        changes.append((path, before, content))
    allowed = set(files).union(*(p.parents for p in files))
    if any(p not in allowed or p.is_symlink() for p in root.rglob("*")):
        raise Failure("conflict", f"Unexpected local plugin contents at {root}")
    changed = apply(changes)
    return dict(
        status="ok",
        changed=changed,
        marketplace=str(root),
        plugin=f"{name}@{market}",
        messages=[
            f"Private marketplace {root}",
            f"Plugin {name}@{market}",
            "Add the marketplace and install this plugin in your chosen client.",
        ],
    )
