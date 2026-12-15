"""Track only client files and entries provisioned by setup_agent.py."""

import hashlib
import json
import sys
from pathlib import Path

from .bindings import edit, server, settings
from .hooks import connect
from .integrations import CLIENTS, SKILL, apply, clients, original, skill_path
from .sources import Failure
from .workspaces import named


def maintain(uninstall, client=None, workspace=None):
    receipt = Path.home().resolve() / ".syndesmos/agent/clients.json"
    before = original(receipt)
    records = json.loads(before) if before is not None else {}
    previous = set(records)
    if client:
        for target in clients(client):
            record = records.setdefault(target, {"maps": []})
            if workspace and workspace not in record["maps"]:
                record["maps"].append(workspace)
    changes = []
    content = SKILL.read_bytes()
    for target, record in records.items():
        if target not in CLIENTS:
            raise ValueError("Unexpected client record")
        skill = skill_path(target)
        path = settings(target)
        locations = [str(skill), str(path)]
        if record.setdefault("locations", locations) != locations:
            raise ValueError(f"Restore the original {target} settings location first")
        if target not in previous or "digest" in record:
            existing = original(skill)
            if existing is not None and existing != content:
                if hashlib.sha256(existing).hexdigest() != record.get("digest"):
                    raise ValueError(
                        f"Preserving modified skill at {skill}. Back it up and move it first"
                    )
            if existing is None or "digest" in record:
                changes.append((skill, existing, None if uninstall else content))
                # Keep the old digest until all skill updates have succeeded.
                record.setdefault("digest", hashlib.sha256(content).hexdigest())
        if not record["maps"]:
            continue
        initial = updated = original(path)
        owned = []
        for name in record["maps"]:
            database = named(name)
            if not uninstall:
                with connect(database) as db:
                    for (root,) in db.execute("SELECT root FROM members"):
                        if path.is_relative_to(root) or skill.is_relative_to(root):
                            raise ValueError(
                                "Choose client settings outside the workspace"
                            )
            after = edit(
                target,
                path,
                updated,
                "syndesmos-" + name,
                server(database),
                not uninstall,
            )
            if after != updated or name in record.get("owned", []):
                owned.append(name)
            updated = after
        record["maps"] = record["owned"] = owned
        changes.append((path, initial, updated))
    # Save ownership before writes so an interrupted install can be repaired.
    if not uninstall and records:
        pending = json.dumps(records, sort_keys=True).encode()
        apply([(receipt, before, pending)])
        for record in records.values():
            if "digest" in record:
                record["digest"] = hashlib.sha256(content).hexdigest()
        changes.append((receipt, pending, json.dumps(records, sort_keys=True).encode()))
    apply(changes)
    return {target: entry["maps"] for target, entry in records.items()}


if __name__ == "__main__":
    try:
        print(json.dumps(dict(clients=maintain(**json.loads(sys.argv[1])))))
    except (Failure, ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
        print(json.dumps(dict(error=str(exc))))
